"""Exercise policy scope, revocation and concurrent edits on an owned disposable DB."""
import asyncio
from datetime import date, timedelta
import json
from pathlib import Path
from secrets import token_urlsafe
import sys
from uuid import uuid4
from check_authorization import validate_environment

async def run():
    marker = validate_environment()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select, text, func
    from sqlalchemy.exc import DBAPIError
    from main import app
    from app.database import AsyncSessionLocal, engine
    from app.core.security import hash_password
    from app.modules.organization.models.organization import Organization
    from app.modules.organization.models.branch import Branch
    from app.modules.identity.models.user import User
    from app.modules.authorization.models.permission import Permission
    from app.modules.authorization.models.role import Role
    from app.modules.authorization.models.role_permission import RolePermission
    from app.modules.authorization.models.role_assignment import RoleAssignment
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
    from app.modules.membership.models import MembershipPolicyVersion
    from app.modules.membership.services.policies import purchase_policy_snapshot
    passed = []
    def check(condition, label):
        if not condition: raise AssertionError(label)
        passed.append(label)
    secret = token_urlsafe(24)
    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id', true)")) != marker:
            raise RuntimeError("Disposable database ownership mismatch")
        org = Organization(client_id=marker,code=marker,name="Membership policy fixture",slug=marker,
            hostname="membership.invalid",timezone="UTC",validity_until=date.today()+timedelta(days=30))
        foreign = Organization(client_id=marker+"f",code=marker+"f",name="Other tenant",slug=marker+"f",
            hostname="membership-foreign.invalid",timezone="UTC",validity_until=date.today()+timedelta(days=30))
        db.add_all([org,foreign]);await db.flush()
        a = Branch(organization_id=org.id,code="A",name="Branch A",timezone="UTC",country_code="IN",currency_code="INR")
        b = Branch(organization_id=org.id,code="B",name="Branch B",timezone="UTC",country_code="IN",currency_code="INR")
        f = Branch(organization_id=foreign.id,code="F",name="Foreign branch",timezone="UTC",country_code="IN",currency_code="INR")
        db.add_all([a,b,f]);await db.flush()
        permissions={p.code:p.id for p in await db.scalars(select(Permission))}
        users={}
        for name,code_list,scope in (
            ("manager",["MEMBERSHIP_POLICY_VIEW","MEMBERSHIP_POLICY_MANAGE"],None),
            ("reader",["MEMBERSHIP_POLICY_VIEW"],None),
            ("branch",["MEMBERSHIP_POLICY_VIEW","MEMBERSHIP_POLICY_MANAGE"],a.id),
            ("none",[],None),
        ):
            user=User(organization_id=org.id,username=name,password_hash=hash_password(secret))
            role=Role(organization_id=org.id,code=name,name=name,role_type="CUSTOM")
            db.add_all([user,role]);await db.flush();users[name]=user
            for code in code_list: db.add(RolePermission(role_id=role.id,permission_id=permissions[code]))
            db.add(RoleAssignment(organization_id=org.id,user_id=user.id,role_id=role.id,branch_id=scope))
    async with AsyncClient(transport=ASGITransport(app=app),base_url="http://membership.invalid") as client:
        headers={}
        for name in users:
            response=await client.post("/auth/login",json={"hostname":"membership.invalid","username":name,"password":secret})
            if response.status_code!=200:raise AssertionError("Fixture login: "+response.text[:500])
            headers[name]={"Authorization":"Bearer "+response.json()["access_token"]}
        async def call(method,path,body=None,actor="manager",expect=200):
            response=await client.request(method,path,json=body,headers=headers[actor])
            if response.status_code!=expect:
                raise AssertionError(f"{method} {path}: expected {expect}, got {response.status_code}: {response.text[:800]}")
            return response.json()
        base="/memberships/policies"
        branch_path=base+"?branch_id="+str(a.id)
        def write(document, values, allowed=None):
            result={"expected_revision":document["revision"],
                "expected_organization_revision":document["organization_revision"],
                "values":values,"reason":"Reviewed synthetic policy"}
            if allowed is not None:result["overridable_keys"]=allowed
            return result
        context=await call("GET",base+"/context",actor="branch")
        check([item["id"] for item in context["branches"]]==[str(a.id)] and not context["organization_access"],
              "branch policy context excludes unassigned and foreign branches")
        await call("GET",base,actor="branch",expect=403)
        await call("GET",base+"?branch_id="+str(b.id),actor="branch",expect=403)
        await call("GET",base+"?branch_id="+str(f.id),expect=403)
        await call("GET",base+"/context",actor="none",expect=403)
        check(True,"scope and tenant denials do not reveal policy values")
        initial=await call("GET",base)
        check(initial["revision"]==0 and initial["values"]["package_activation"]=="FULL_PAYMENT"
              and initial["overridable_keys"]==[],"unconfigured organization has safe defaults and no branch override authority")
        await call("PUT",base,write(initial,initial["values"],[]),actor="reader",expect=403)
        read=await call("GET",base,actor="reader")
        check(read["can_edit"] is False,"read-only policy access does not grant writes")
        document=await call("PUT",base,write(initial,initial["values"],["package_activation","package_pause_allowed","discount_stacking"]))
        check(document["revision"]==1,"policies can be prepared before membership capability commissioning")
        branch=await call("GET",branch_path,actor="branch")
        await call("PUT",branch_path,write(branch,{"membership_full_payment_required":False}),actor="branch",expect=403)
        await call("PUT",branch_path,write(branch,{},[]),actor="branch",expect=422)
        check(True,"branch cannot alter locked values or delegate its own override authority")
        branch=await call("PUT",branch_path,write(branch,{"package_activation":"PAID_VALUE","package_pause_allowed":True}),actor="branch")
        check(branch["values"]["package_activation"]=="PAID_VALUE" and branch["values"]["membership_full_payment_required"],
              "allowed branch settings resolve over inherited organization values")
        async with AsyncSessionLocal.begin() as db:
            snapshot=await purchase_policy_snapshot(db,org.id,a.id)
        old_branch=branch
        document=await call("PUT",base,write(document,{**document["values"],"membership_pause_days_limit":15},["package_activation","package_pause_allowed","discount_stacking"]))
        branch=await call("GET",branch_path,actor="branch")
        check(branch["values"]["package_activation"]=="PAID_VALUE" and branch["values"]["membership_pause_days_limit"]==15,
              "unrelated organization changes retain authorized overrides and update inherited values")
        await call("PUT",branch_path,write(old_branch,{}),actor="branch",expect=409)
        check(True,"branch edit requires review of the current organization revision")
        document=await call("PUT",base,write(document,document["values"],["package_pause_allowed","discount_stacking"]))
        branch=await call("GET",branch_path,actor="branch")
        check(branch["values"]["package_activation"]=="FULL_PAYMENT" and "package_activation" in branch["suppressed_overrides"],
              "organization revocation immediately suppresses an old override")
        document=await call("PUT",base,write(document,document["values"],["package_activation","package_pause_allowed","discount_stacking"]))
        branch=await call("GET",branch_path,actor="branch")
        check(branch["values"]["package_activation"]=="FULL_PAYMENT","regrant does not silently reactivate revoked branch values")
        branch=await call("PUT",branch_path,write(branch,{"package_activation":"PAID_VALUE"}),actor="branch")
        check(branch["values"]["package_activation"]=="PAID_VALUE" and not branch["values"]["package_pause_allowed"],
              "branch explicitly reviews regranted override and can remove other overrides")
        check(snapshot["values"]["package_activation"]=="PAID_VALUE" and snapshot["values"]["membership_pause_days_limit"]==30
              and snapshot["organization_revision"]==1,"detached purchase snapshot retains original policy terms")
        changed=write(branch,{"package_activation":"PART_PAYMENT_FULL_BENEFITS"})
        results=await asyncio.gather(*[client.put(branch_path,json=changed,headers=headers["branch"]) for _ in range(2)])
        check(sorted(item.status_code for item in results)==[200,409],
              "simultaneous branch saves commit one reviewed revision: "+str([(item.status_code,item.text[:120]) for item in results]))
        branch=await call("GET",branch_path,actor="branch")
        document=await call("GET",base)
        results=await asyncio.gather(
            client.put(base,json=write(document,document["values"],[]),headers=headers["manager"]),
            client.put(branch_path,json=write(branch,{"package_activation":"PAID_VALUE"}),headers=headers["branch"]),
        )
        statuses=[item.status_code for item in results]
        check(statuses in ([200,200],[200,409]),"organization revocation and branch edits serialize: "+str(statuses))
        branch=await call("GET",branch_path,actor="branch")
        check(branch["values"]["package_activation"]=="FULL_PAYMENT" and branch["overrides"]=={},
              "completed revocation wins over every prior branch override")
        history=await call("GET",base+"/history?branch_id="+str(a.id)+"&limit=1",actor="branch")
        page2=await call("GET",base+"/history?branch_id="+str(a.id)+"&limit=1&offset=1",actor="branch")
        check(history["has_more"] and history["items"][0]["id"]!=page2["items"][0]["id"],
              "policy history is paginated with distinct immutable revisions")
        await call("GET",base+"/history?branch_id="+str(b.id),actor="branch",expect=403)
        check(True,"history has independent branch authorization")
    async with AsyncSessionLocal.begin() as db:
        versions=(await db.scalars(select(MembershipPolicyVersion).where(MembershipPolicyVersion.organization_id==org.id))).all()
        events=(await db.scalars(select(ConfigurationAuditEvent).where(ConfigurationAuditEvent.organization_id==org.id,
            ConfigurationAuditEvent.action=="MEMBERSHIP_POLICY_CHANGED"))).all()
        check(len(events)==len(versions) and all(event.actor_user_id and event.reason and event.details.get("request_id") for event in events),
              "every committed revision has one actor reason and request-correlated audit event")
        row_id=versions[0].id
    for action in ("UPDATE membership_policy_versions SET reason='changed' WHERE id=:id",
                   "DELETE FROM membership_policy_versions WHERE id=:id"):
        try:
            async with AsyncSessionLocal.begin() as db: await db.execute(text(action),{"id":row_id})
        except DBAPIError:pass
        else:raise AssertionError("PostgreSQL permitted rewriting policy history")
    check(True,"PostgreSQL rejects rewriting or deleting published policy evidence")
    try:
        async with AsyncSessionLocal.begin() as db:
            db.add(MembershipPolicyVersion(organization_id=org.id,branch_id=f.id,scope="BRANCH",scope_id=f.id,
                revision=1,organization_revision=0,values={},override_grants={},actor_user_id=users["manager"].id,reason="Invalid cross-tenant scope"))
    except DBAPIError:pass
    else:raise AssertionError("PostgreSQL accepted a foreign tenant branch")
    check(True,"database foreign key enforces policy branch tenant ownership")
    await engine.dispose()
    return {"status":"pass","cases_passed":len(passed),"cases":passed,
            "fixtures":"Synthetic tenants committed only inside owned disposable database; no sales workflow claimed"}

if __name__=="__main__":print(json.dumps(asyncio.run(run()),indent=2))
