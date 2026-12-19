"""Benefit purchase, use, correction and reporting in an owned disposable database."""
import asyncio
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
from secrets import token_urlsafe
import sys
from uuid import UUID, uuid4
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
    from app.modules.customer.models.customer import Customer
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
        manager_codes=["MEMBERSHIP_VIEW","MEMBERSHIP_PLAN_MANAGE","MEMBERSHIP_SELL","MEMBERSHIP_REDEEM","MEMBERSHIP_MANAGE","MEMBERSHIP_CANCEL","MEMBERSHIP_POLICY_VIEW","MEMBERSHIP_POLICY_MANAGE","BILLING_VIEW","BILLING_CREATE","BILLING_REFUND"]
        # Empty migrations provision new permissions, not every legacy catalogue
        # entry. Supply only the synthetic fixture's prerequisites.
        for code in manager_codes:
            if code not in permissions:
                permission=Permission(code=code,name=code,module=code.split("_",1)[0],status="ACTIVE")
                db.add(permission);await db.flush();permissions[code]=permission.id
        for name,codes,scope,owner in (
            ("manager",manager_codes,None,org),
            ("reader",["MEMBERSHIP_VIEW"],None,org),
            ("cashier",["MEMBERSHIP_VIEW","MEMBERSHIP_SELL","MEMBERSHIP_REDEEM","BILLING_CREATE","BILLING_VIEW"],a.id,org),
            ("foreign",manager_codes,None,foreign),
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
        bs_b=BranchService(organization_id=org.id,branch_id=b.id,service_id=service.id,price=400,status=True)
        db.add_all([bs_a,bs_b])
        customer=Customer(organization_id=org.id,customer_code="C1",first_name="Benefit",last_name="Customer")
        other_customer=Customer(organization_id=org.id,customer_code="C2",first_name="Another",last_name="Customer")
        foreign_customer=Customer(organization_id=foreign.id,customer_code="F1",first_name="Foreign",last_name="Customer")
        db.add_all([customer,other_customer,foreign_customer])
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
        definition={"kind":"MEMBERSHIP","name":"All-service membership","description":"Synthetic retained terms",
            "currency_code":"INR","validity_days":90,"price":"1000","discount_percent":"10",
            "eligible_branch_ids":[str(a.id),str(b.id)],"components":[]}
        member=await call("POST",base,{"code":"MEM","definition":definition,"reason":"Reviewed fixture"},expect=201)
        package={**definition,"kind":"PACKAGE","name":"Three prepaid visits","discount_percent":"0",
            "components":[{"service_id":str(service.id),"quantity":3,"allocated_value":"1000"}]}
        pack=await call("POST",base,{"code":"PACK","definition":package,"reason":"Reviewed fixture"},expect=201)
        quote_body={"branch_id":str(a.id),"customer_id":str(customer.id),"plan_id":member["id"]}
        await call("POST","/memberships/accounts/quote",quote_body,expect=403)
        check(True,"uncommissioned membership sale is denied")
        from app.modules.configuration.models import CapabilityDefinition,OrganizationCapability
        async with AsyncSessionLocal.begin() as db:
            cap=await db.scalar(select(CapabilityDefinition).where(CapabilityDefinition.capability_key=="MEMBERSHIPS_PACKAGES"))
            if cap is None:
                cap=CapabilityDefinition(capability_key="MEMBERSHIPS_PACKAGES",name="Memberships",group_key="TEST",classification="OPTIONAL",branch_override_allowed=True)
                db.add(cap);await db.flush()
            db.add(OrganizationCapability(organization_id=org.id,capability_id=cap.id,configured_state="ENABLED"))
        await call("POST","/memberships/accounts/quote",quote_body,expect=409)
        policy=await call("GET","/memberships/policies")
        policy=await call("PUT","/memberships/policies",{"expected_revision":policy["revision"],
            "expected_organization_revision":policy["organization_revision"],
            "values":{**policy["values"],"membership_pause_allowed":True,"package_pause_allowed":True},
            "overridable_keys":[],"reason":"Reviewed fixture activation and refund rules"})
        check(True,"sale requires an explicitly reviewed organization policy")
        await call("POST","/memberships/accounts/quote",quote_body,actor="reader",expect=403)
        await call("POST","/memberships/accounts/quote",{**quote_body,"branch_id":str(b.id)},actor="cashier",expect=403)
        check(True,"sale enforces action and assigned branch permissions")
        async def quote(plan):
            return await call("POST","/memberships/accounts/quote",{**quote_body,"plan_id":plan["id"]})
        def purchase(quoted,paid="1000"):
            return {"idempotency_key":str(uuid4()),"branch_id":str(a.id),"customer_id":str(customer.id),
                "benefit_purchase":{key:quoted[key] for key in ("plan_id","plan_version_id","quote_hash")},
                "payments":[{"amount":paid,"method":"CASH"}] if Decimal(paid) else []}
        async def account(id,branch=a,actor="manager"):
            return await call("GET",f"/memberships/accounts/{id}?branch_id={branch.id}",actor=actor)
        def sale(account_id=None,member_id=None,branch=a,quantity=1):
            result={"idempotency_key":str(uuid4()),"branch_id":str(branch.id),"customer_id":str(customer.id),
                "lines":[{"branch_service_id":str(bs_a.id if branch.id==a.id else bs_b.id),"quantity":quantity}]}
            if account_id:result["lines"][0]["package_account_id"]=account_id
            if member_id:result["membership_account_id"]=member_id
            return result
        await call("POST","/memberships/accounts/quote",{**quote_body,"customer_id":str(foreign_customer.id)},expect=422)
        check(True,"purchase cannot bind a customer from another tenant")
        q=await quote(member);pending=await call("POST","/billing/invoices",purchase(q,"500"),expect=201)
        mid=pending["benefit_purchase"]["account_id"]
        check((await account(mid))["status"]=="PENDING_PAYMENT","membership waits for full original-invoice payment")
        await call("POST","/billing/invoices",sale(member_id=mid),expect=409)
        payment={"idempotency_key":str(uuid4()),"amount":"500","method":"CASH"}
        await call("POST",f"/billing/invoices/{pending['id']}/payments",payment,expect=201)
        active=await account(mid);started=active["started_on"]
        check(active["status"]=="ACTIVE" and started,"settling original bill activates membership once")
        await call("GET",f"/memberships/accounts/{mid}?branch_id={f.id}",actor="foreign",expect=404)
        await call("POST","/billing/invoices",{**sale(member_id=mid),"customer_id":str(other_customer.id)},expect=422)
        check(True,"tenant and customer identity prevent borrowing another person's membership")
        stale=q
        member=await call("PUT",base+"/"+member["id"],{"expected_revision":member["revision"],
            "definition":{**definition,"discount_percent":"15"},"reason":"New sales terms only"})
        await call("POST","/billing/invoices",purchase(stale),expect=409)
        check((await account(mid))["discount_percent"]=="10","stale purchase quote rejected while sold membership retains original percentage")
        reversal={"idempotency_key":str(uuid4()),"expected_revision":active["revision"],
            "payment_id":pending["payments"][0]["id"],"amount":"100","reason":"Correct original tender"}
        reverse=await call("POST",f"/memberships/accounts/{mid}/reverse-payment",reversal)
        check(reverse["account"]["status"]=="PAYMENT_HOLD","payment correction suspends underfunded membership")
        check(reverse==await call("POST",f"/memberships/accounts/{mid}/reverse-payment",reversal),
            "purchase payment correction replays one original result")
        await call("POST","/billing/invoices",sale(member_id=mid),expect=409)
        await call("POST",f"/billing/invoices/{pending['id']}/payments",
            {"idempotency_key":str(uuid4()),"amount":"100","method":"CASH"},expect=201)
        check((await account(mid))["started_on"]==started,"replacement funding restores access without restarting the term")
        state_before=await account(mid)
        preview=await call("POST","/billing/benefit-preview",sale(member_id=mid))
        check(preview["discount_amount"]=="40.00" and (await account(mid))["revision"]==state_before["revision"],
            "benefit preview prices all-service membership without consuming it")
        bill=await call("POST","/billing/invoices",sale(member_id=mid),actor="cashier",expect=201)
        check(bill["discount_amount"]=="40.00" and bill["total_amount"]=="360.00","cashier applies governed member discount without manual discount permission")
        await call("POST",f"/billing/invoices/{pending['id']}/credits",
            {"idempotency_key":str(uuid4()),"amount":"1000","reason":"Generic bypass attempt"},expect=409)
        check(True,"ordinary credit cannot bypass purchased cancellation policy")
        q=await quote(pack);intent=purchase(q)
        same=await asyncio.gather(*[call("POST","/billing/invoices",intent,expect=201) for _ in range(2)])
        pid=same[0]["benefit_purchase"]["account_id"]
        check(same[0]==same[1],"concurrent purchase retry returns one contract and original receipt")
        changed={**intent,"payments":[]}
        await call("POST","/billing/invoices",changed,expect=409)
        check(True,"purchase key cannot change financial intent")
        attempt=sale(account_id=pid,branch=b,quantity=2)
        contenders=await asyncio.wait_for(asyncio.gather(*[
            client.post("/billing/invoices",json={**attempt,"idempotency_key":str(uuid4())},headers=headers["manager"])
            for _ in range(2)]),timeout=35)
        check(sorted(r.status_code for r in contenders)==[201,409],
            "concurrent desks cannot consume the same final package visits: "+str([(r.status_code,r.text[:120]) for r in contenders]))
        service_bill=next(r.json() for r in contenders if r.status_code==201)
        check(service_bill["prepaid_amount"]=="800.00" and service_bill["total_amount"]=="0.00",
            "prepaid service delivery does not collect or tax the catalogue price twice")
        async def report(branch):
            async with AsyncSessionLocal() as db:
                day=(await db.scalar(select(func.current_timestamp()))).date().isoformat()
            value=await call("GET",f"/reports/sales-revenue?branch_id={branch.id}&from_date={day}&to_date={day}")
            return value["results"][0]
        delivered=await report(b);selling=await report(a)
        check(Decimal(delivered["package_delivered_net_value"])==Decimal("666.67")
            and Decimal(delivered["total_recorded_collections"])==0
            and Decimal(selling["unused_package_allocation_as_of_now"])==Decimal("333.33"),
            "serving branch records original allocation and selling branch retains unused obligation without duplicate tender")
        remaining=await account(pid)
        check(remaining["components"][0]["remaining_quantity"]==1,"service invoice posts original package quantity once")
        await call("GET",f"/memberships/accounts/{pid}?branch_id={b.id}",actor="cashier",expect=403)
        check(True,"benefit read enforces assigned branch scope")
        restoration={"idempotency_key":str(uuid4()),"reason":"Undelivered service correction"}
        restored=await call("POST",f"/billing/invoices/{service_bill['id']}/restore-benefits",restoration,expect=201)
        again=await call("POST",f"/billing/invoices/{service_bill['id']}/restore-benefits",restoration,expect=201)
        check(restored==again and (await account(pid))["components"][0]["remaining_quantity"]==3,
            "zero-charge correction restores original units once without fabricated cash credit")
        await call("POST",f"/billing/invoices/{service_bill['id']}/restore-benefits",
            {**restoration,"idempotency_key":str(uuid4())},expect=409)
        check(True,"new correction key cannot restore the same service twice")
        check(Decimal((await report(b))["package_delivered_net_value"])==0
            and Decimal((await report(a))["unused_package_allocation_as_of_now"])==Decimal("1000"),
            "restored service reverses delivered allocation and restores original selling-branch obligation")
        used=await call("POST","/billing/invoices",sale(account_id=pid),expect=201)
        c=await account(pid);lifecycle={"idempotency_key":str(uuid4()),"expected_revision":c["revision"],"reason":"Customer requested pause","days":2}
        paused=await call("POST",f"/memberships/accounts/{pid}/pause",lifecycle)
        check(paused["status"]=="PAUSED","pause follows purchased allowance")
        await call("POST","/billing/invoices",sale(account_id=pid),expect=409)
        resumed=await call("POST",f"/memberships/accounts/{pid}/resume",{"idempotency_key":str(uuid4()),
            "expected_revision":paused["revision"],"reason":"Customer returned early"})
        check(resumed["status"]=="ACTIVE","explicit early resume preserves original purchase")
        cancel_quote=await call("GET",f"/memberships/accounts/{pid}/cancellation-quote")
        returns=[{"payment_id":cancel_quote["original_payments"][0]["id"],"amount":cancel_quote["refund"]}]
        cancellation={"idempotency_key":str(uuid4()),"expected_revision":resumed["revision"],
            "quote_hash":cancel_quote["quote_hash"],"returns":returns,"reason":"Refund remaining visits"}
        cancelled=await call("POST",f"/memberships/accounts/{pid}/cancel",cancellation)
        check(cancelled["account"]["status"]=="CANCELLED" and cancelled["cancellation"]["credit"]=="666.67",
            "cancellation returns exact original unused allocation")
        check(cancelled==await call("POST",f"/memberships/accounts/{pid}/cancel",cancellation),
            "cancellation retry retains original result")
        await call("POST",f"/billing/invoices/{used['id']}/restore-benefits",
            {"idempotency_key":str(uuid4()),"reason":"Attempt cancelled revival"},expect=409)
        check(True,"service correction cannot revive cancelled purchased benefits")
        cancelled_report=await report(a)
        check(Decimal(cancelled_report["unused_package_allocation_as_of_now"])==0
            and Decimal(cancelled_report["package_delivered_net_value"])==Decimal("333.33")
            and Decimal(cancelled_report["total_recorded_collections"])==Decimal("1333.33"),
            "cancellation retains delivered value and nets only the original tender refund")
        await call("POST",f"/billing/invoices/{bill['id']}/credits",
            {"idempotency_key":str(uuid4()),"amount":"360","reason":"Correct entire service","restore_benefits":True},expect=201)
        check(Decimal((await call("GET",f"/memberships/accounts/{mid}/cancellation-quote"))["credit"])==Decimal("1000"),
            "fully corrected member service reverses its use without rewriting the original discount")
        raced=await call("POST","/billing/invoices",purchase(await quote(pack)),expect=201)
        rid=raced["benefit_purchase"]["account_id"];review=await call("GET",f"/memberships/accounts/{rid}/cancellation-quote")
        cancel={"idempotency_key":str(uuid4()),"expected_revision":review["revision"],"quote_hash":review["quote_hash"],
            "reason":"Cancellation versus service race","returns":[{"payment_id":review["original_payments"][0]["id"],"amount":review["refund"]}]}
        racing=await asyncio.wait_for(asyncio.gather(
            client.post(f"/memberships/accounts/{rid}/cancel",json=cancel,headers=headers["manager"]),
            client.post("/billing/invoices",json=sale(account_id=rid,branch=b),headers=headers["manager"])),timeout=35)
        statuses=[r.status_code for r in racing]
        check(statuses in ([200,409],[409,201]),"cancellation and service use serialize without refunding delivered value: "+str([(r.status_code,r.text[:100]) for r in racing]))
        race_state=await account(rid)
        check((race_state["status"],race_state["components"][0]["remaining_quantity"]) in (("CANCELLED",3),("ACTIVE",2)),
            "cancellation race retains one consistent quantity and contract state")
        async with AsyncSessionLocal.begin() as db:
            enabled=await db.scalar(select(OrganizationCapability).where(OrganizationCapability.organization_id==org.id,
                OrganizationCapability.capability_id==cap.id))
            enabled.configured_state="DISABLED"
        await call("POST","/memberships/accounts/quote",quote_body,expect=403)
        check((await account(mid))["status"]=="ACTIVE","stopping new sales preserves existing paid obligations")
        await call("POST","/billing/invoices",sale(member_id=mid),expect=201)
        check(True,"existing paid member can redeem after new sales are disabled")
        check((await account(mid))["started_on"]==started,"membership use never restarts the original term")
    from app.modules.membership.models.account import BenefitAccount,BenefitEvent
    async with AsyncSessionLocal() as db:
        count=await db.scalar(select(func.count()).select_from(BenefitAccount).where(BenefitAccount.purchase_invoice_id==UUID(same[0]["id"])))
        check(count==1,"one retained contract exists for duplicate purchase")
        protected=False
        try:
            await db.execute(text("UPDATE benefit_events SET quantity_delta=99 WHERE account_id=:id"),{"id":pid})
            await db.commit()
        except DBAPIError:
            await db.rollback();protected=True
        check(protected,"PostgreSQL rejects rewriting posted benefit evidence")
    for sql,params,label in (
        ("UPDATE invoice_lines SET unit_price=unit_price+1 WHERE invoice_id=:id",{"id":same[0]["id"]},"original purchase line cannot be rewritten"),
        ("UPDATE invoices SET subtotal=subtotal+1 WHERE id=:id",{"id":same[0]["id"]},"original purchase header cannot be rewritten"),
        ("UPDATE benefit_accounts SET terms='{}'::jsonb,revision=revision+1 WHERE id=:id",{"id":pid},"purchased terms cannot be replaced"),
    ):
        async with AsyncSessionLocal() as db:
            protected=False
            try:
                await db.execute(text(sql),params);await db.commit()
            except DBAPIError:
                await db.rollback();protected=True
            check(protected,label)
    await engine.dispose()
    return {"status":"pass","cases_passed":len(passed),"cases":passed,"fixtures":"Owned disposable database only; no salon data"}

if __name__=="__main__":
    print(json.dumps(asyncio.run(run()),indent=2))
