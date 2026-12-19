"""Plan publication/scope checks against an explicitly owned disposable database."""
import asyncio
from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path
from secrets import token_urlsafe
import sys
from uuid import uuid4
from check_authorization import validate_environment

async def run():
    marker=validate_environment()
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from httpx import ASGITransport,AsyncClient
    from sqlalchemy import select,text,func
    from sqlalchemy.exc import DBAPIError
    from main import app
    from app.database import AsyncSessionLocal,engine
    from app.core.security import hash_password
    from app.modules.organization.models.organization import Organization
    from app.modules.organization.models.branch import Branch
    from app.modules.identity.models.user import User
    from app.modules.authorization.models.permission import Permission
    from app.modules.authorization.models.role import Role
    from app.modules.authorization.models.role_permission import RolePermission
    from app.modules.authorization.models.role_assignment import RoleAssignment
    from app.modules.catalog.models.service import Service
    from app.modules.catalog.models.service_category import ServiceCategory
    from app.modules.catalog.models.service_audience import ServiceAudience
    from app.modules.catalog.models.branch_service import BranchService
    from app.modules.membership.models.plan import BenefitPlan,BenefitPlanVersion
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
    passed=[]
    def check(value,label):
        if not value:raise AssertionError(label)
        passed.append(label)
    secret=token_urlsafe(24)
    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id',true)"))!=marker:
            raise RuntimeError("Disposable database ownership mismatch")
        def organization(suffix,hostname):
            return Organization(client_id=marker+suffix,code=marker+suffix,name="Benefit plan fixture",slug=marker+suffix,
                hostname=hostname,timezone="UTC",validity_until=date.today()+timedelta(days=30))
        org=organization("p","plans.invalid");foreign=organization("pf","plans-foreign.invalid")
        db.add_all([org,foreign]);await db.flush()
        def branch(owner,code,currency="INR"):
            return Branch(organization_id=owner.id,code=code,name="Branch "+code,country_code="IN",currency_code=currency,timezone="UTC")
        a=branch(org,"A");b=branch(org,"B");usd=branch(org,"USD","USD");f=branch(foreign,"F")
        db.add_all([a,b,usd,f]);await db.flush()
        permissions={item.code:item.id for item in await db.scalars(select(Permission))}
        users={}
        for name,codes,scope,owner in (
            ("manager",["MEMBERSHIP_VIEW","MEMBERSHIP_PLAN_MANAGE"],None,org),
            ("reader",["MEMBERSHIP_VIEW"],None,org),
            ("clerk",["MEMBERSHIP_VIEW"],a.id,org),
            ("branch_manager",["MEMBERSHIP_VIEW","MEMBERSHIP_PLAN_MANAGE"],a.id,org),
            ("branch_only",["MEMBERSHIP_PLAN_MANAGE"],a.id,org),
            ("none",[],None,org),
            ("foreign",["MEMBERSHIP_VIEW","MEMBERSHIP_PLAN_MANAGE"],None,foreign),
        ):
            user=User(organization_id=owner.id,username=name,password_hash=hash_password(secret))
            role=Role(organization_id=owner.id,code=name,name=name,role_type="CUSTOM")
            db.add_all([user,role]);await db.flush();users[name]=user
            for code in codes:db.add(RolePermission(role_id=role.id,permission_id=permissions[code]))
            db.add(RoleAssignment(organization_id=owner.id,user_id=user.id,role_id=role.id,branch_id=scope))
        category=ServiceCategory(organization_id=org.id,code="CARE",name="Care")
        audience=ServiceAudience(organization_id=org.id,code="UNISEX",name="Unisex")
        other_category=ServiceCategory(organization_id=foreign.id,code="CARE",name="Foreign care")
        other_audience=ServiceAudience(organization_id=foreign.id,code="UNISEX",name="Unisex")
        db.add_all([category,audience,other_category,other_audience]);await db.flush()
        service=Service(organization_id=org.id,category_id=category.id,service_audience_id=audience.id,code="CUT",name="Haircut",duration_minutes=30)
        other_service=Service(organization_id=foreign.id,category_id=other_category.id,service_audience_id=other_audience.id,code="CUT",name="Foreign haircut",duration_minutes=30)
        db.add_all([service,other_service]);await db.flush()
        bs_a=BranchService(organization_id=org.id,branch_id=a.id,service_id=service.id,price=400)
        bs_b=BranchService(organization_id=org.id,branch_id=b.id,service_id=service.id,price=400,status=False)
        db.add_all([bs_a,bs_b])
    async with AsyncClient(transport=ASGITransport(app=app),base_url="http://plans.invalid") as client:
        headers={}
        for name in users:
            hostname="plans-foreign.invalid" if name=="foreign" else "plans.invalid"
            response=await client.post("http://"+hostname+"/auth/login",json={"hostname":hostname,"username":name,"password":secret})
            if response.status_code!=200:raise AssertionError("Fixture login: "+response.text[:500])
            headers[name]={"Authorization":"Bearer "+response.json()["access_token"]}
        async def call(method,path,body=None,actor="manager",expect=200):
            url=("http://plans-foreign.invalid" if actor=="foreign" else "http://plans.invalid")+path
            response=await client.request(method,url,json=body,headers=headers[actor])
            if response.status_code!=expect:
                raise AssertionError(f"{method} {path}: expected {expect}, got {response.status_code}: {response.text[:800]}")
            return response.json()
        base="/memberships/plans"
        definition={"kind":"MEMBERSHIP","name":"Save 10%_","description":"All service savings","currency_code":"INR",
            "validity_days":90,"price":"1000","discount_percent":"10","eligible_branch_ids":[str(a.id)],"components":[]}
        def create(code,terms=None):return {"code":code,"definition":deepcopy(terms or definition),"reason":"Reviewed synthetic plan"}
        context=await call("GET",base+"/context",actor="clerk")
        check(not context["organization_access"] and [row["id"] for row in context["branches"]]==[str(a.id)],
            "branch plan context excludes unassigned and foreign branches")
        for actor in ("clerk","branch_manager","reader","none"):
            await call("POST",base,create("DENIED"),actor=actor,expect=403)
        check(True,"only organization plan administrators may publish definitions")
        await call("GET",base+"/context",actor="branch_only",expect=403)
        await call("GET",base+"/context",actor="none",expect=403)
        await call("GET",base,actor="clerk",expect=403)
        await call("GET",base+"?branch_id="+str(b.id),actor="clerk",expect=403)
        await call("GET",base+"?branch_id="+str(f.id),actor="clerk",expect=403)
        await call("GET",base+"/lookups",actor="reader",expect=403)
        check(True,"read APIs enforce organization or assigned branch scope")
        plan=await call("POST",base,create("SAVE"),expect=201)
        check(plan["definition"]["service_scope"]=="ALL" and plan["version_revision"]==1,
            "membership publishes all-service discount with immutable version identity")
        await call("POST",base,create("SAVE"),expect=409)
        check(True,"duplicate plan code returns conflict without duplicate history")
        for branches in ([str(f.id)],[str(usd.id)],[str(uuid4())]):
            await call("POST",base,create("INVALID",{**definition,"eligible_branch_ids":branches}),expect=422)
        check(True,"eligible branches must be active own-tenant branches in one currency")
        await call("PUT",base+"/"+plan["id"],{"expected_revision":1,"definition":definition,"reason":"Foreign edit"},actor="foreign",expect=404)
        await call("GET",base+"/"+plan["id"]+"/versions",actor="foreign",expect=404)
        check(True,"foreign tenant cannot read plan history or update identity")
        package={**definition,"kind":"PACKAGE","name":"Three visits","discount_percent":"0",
            "components":[{"service_id":str(service.id),"quantity":3,"allocated_value":"1000"}]}
        await call("POST",base,create("BAD_PACKAGE",{**package,"eligible_branch_ids":[str(a.id),str(b.id)]}),expect=422)
        await call("POST",base,create("FOREIGN_SERVICE",{**package,"components":[{"service_id":str(other_service.id),"quantity":3,"allocated_value":"1000"}]}),expect=422)
        check(True,"package requires own active services offered at every eligible branch")
        package_plan=await call("POST",base,create("THREE",package),expect=201)
        check(package_plan["definition"]["components"][0]["allocated_value"]=="1000"
              and package_plan["definition"]["components"][0]["service_name"]=="Haircut",
              "package retains purchased row allocation for three indivisible visits")
        listing=await call("GET",base+"?branch_id="+str(a.id),actor="clerk")
        check(listing["total"]==2 and not listing["can_manage"],"branch reader sees eligible plans without write authority")
        check((await call("GET",base+"?branch_id="+str(b.id)))["total"]==0,"ineligible plans are absent from branch selection")
        check((await call("GET",base+"?search=10%25_"))["total"]==1,"plan search treats percent and underscore literally")
        update={"expected_revision":1,"definition":{**definition,"discount_percent":"15"},"reason":"Reviewed updated savings"}
        results=await asyncio.gather(*[client.put(base+"/"+plan["id"],json=update,headers=headers["manager"]) for _ in range(2)])
        check(sorted(row.status_code for row in results)==[200,409],"concurrent plan edits publish one reviewed version")
        plan=next(row.json() for row in results if row.status_code==200)
        history=await call("GET",base+"/"+plan["id"]+"/versions",actor="reader")
        check(len(history["items"])==2 and history["items"][-1]["definition"]["discount_percent"]=="10"
              and history["items"][0]["definition"]["discount_percent"]=="15","editing plan retains original published terms")
        await call("PUT",base+"/"+plan["id"]+"/status",{"expected_revision":1,"status":"ARCHIVED","reason":"Stale archive"},expect=409)
        plan=await call("PUT",base+"/"+plan["id"]+"/status",{"expected_revision":plan["revision"],"status":"ARCHIVED","reason":"Withdraw new sales"})
        check(plan["status"]=="ARCHIVED" and (await call("GET",base+"?kind=MEMBERSHIP"))["total"]==0
              and (await call("GET",base+"?include_archived=true&kind=MEMBERSHIP"))["total"]==1,
              "archive removes future selection and preserves searchable history")
        check(len((await call("GET",base+"/"+plan["id"]+"/versions"))["items"])==2,"status changes do not invent new financial terms")
        plan=await call("PUT",base+"/"+plan["id"]+"/status",{"expected_revision":plan["revision"],"status":"ACTIVE","reason":"Reviewed for reactivation"})
        check(plan["status"]=="ACTIVE" and plan["version_revision"]==2,"reactivation retains latest published version")
        page=await call("GET",base+"?limit=1&offset=1")
        check(page["total"]==2 and len(page["items"])==1,"server pagination retains independent exact total")
        lookups=await call("GET",base+"/lookups?search=Hair")
        check(len(lookups["services"])==1 and lookups["services"][0]["id"]==str(service.id),"service lookup excludes foreign tenant catalogue")
    async with AsyncSessionLocal() as db:
        events=(await db.scalars(select(ConfigurationAuditEvent).where(ConfigurationAuditEvent.organization_id==org.id,
            ConfigurationAuditEvent.action.like("MEMBERSHIP_PLAN_%")))).all()
        check(len(events)==5 and all(row.actor_user_id==users["manager"].id and row.reason and row.details.get("request_id") for row in events),
            "one actor and request-correlated audit event per committed plan change")
        versions=(await db.scalars(select(BenefitPlanVersion).where(BenefitPlanVersion.organization_id==org.id))).all()
        check(len(versions)==3,"denied and stale writes leave no plan version")
    for statement,params in (
        ("UPDATE benefit_plan_versions SET reason='rewrite' WHERE id=:id",{"id":versions[0].id}),
        ("DELETE FROM benefit_plan_versions WHERE id=:id",{"id":versions[0].id}),
        ("DELETE FROM benefit_plans WHERE id=:id",{"id":plan["id"]}),
        ("UPDATE benefit_plans SET kind='PACKAGE',revision=revision+1 WHERE id=:id",{"id":plan["id"]}),
    ):
        try:
            async with AsyncSessionLocal.begin() as db:await db.execute(text(statement),params)
        except DBAPIError:pass
        else:raise AssertionError("Published plan history was mutable")
    check(True,"PostgreSQL protects published versions and retained plan identity")
    try:
        async with AsyncSessionLocal.begin() as db:
            db.add(BenefitPlanVersion(organization_id=foreign.id,plan_id=plan["id"],revision=99,definition={},
                reason="Invalid tenant version",created_by_user_id=users["foreign"].id))
    except DBAPIError:pass
    else:raise AssertionError("Foreign tenant plan reference accepted")
    check(True,"database rejects cross-tenant version references")
    await engine.dispose()
    return {"status":"pass","cases_passed":len(passed),"cases":passed,
        "fixtures":"Owned disposable database only; plan administration, not purchase/redemption acceptance"}

if __name__=="__main__":print(json.dumps(asyncio.run(run()),indent=2))
