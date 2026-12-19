"""Actual HTTP and concurrent PostgreSQL financial commands; disposable fixtures only."""
import asyncio
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
from secrets import token_urlsafe
import sys
from uuid import UUID, uuid4
from check_authorization import validate_environment


async def run():
    marker = validate_environment()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select, text, func
    from main import app
    from app.core.security import hash_password
    from app.database import AsyncSessionLocal, engine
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
    from app.modules.customer.models.customer import Customer
    from app.modules.billing.models import Invoice, InvoicePayment, CustomerDepositTransaction
    from app.modules.billing.models.financial_command import FinancialCommand
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
    from app.modules.scheduling.models.appointment import Appointment, AppointmentStatus
    from app.modules.scheduling.models.appointment_service import AppointmentService

    passed = []
    secret = token_urlsafe(24)
    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id',true)")) != marker:
            raise RuntimeError("Disposable database ownership marker mismatch")
        org = Organization(client_id=marker, code=marker, name="Finance fixture", slug=marker,
            hostname="finance.invalid", validity_until=date.today()+timedelta(days=30))
        db.add(org); await db.flush()
        def row(model, **values):
            item = model(organization_id=org.id, **values); db.add(item); return item
        a, b = [row(Branch,code=n,name=n,timezone="Asia/Kolkata") for n in ("A","B")]
        customer = row(Customer,customer_code="ONE",first_name="Original")
        category = row(ServiceCategory,code="TEST",name="Test")
        audience = row(ServiceAudience,code="UNISEX",name="Unisex")
        cashier, manager, viewer = [row(User,username=n,password_hash=hash_password(secret)) for n in ("cashier","manager","viewer")]
        roles = [row(Role,code=n,name=n,role_type="CUSTOM") for n in ("CASHIER","MANAGER","VIEWER")]
        await db.flush()
        service = row(Service,category_id=category.id,service_audience_id=audience.id,code="CUT",name="Cut",duration_minutes=30)
        await db.flush()
        rate = row(BranchService,branch_id=a.id,service_id=service.id,price=1000,duration_minutes=30)
        start = datetime.now(timezone.utc)
        appointment = row(Appointment,branch_id=a.id,customer_id=customer.id,appointment_number="DONE",
            scheduled_start=start,scheduled_end=start+timedelta(minutes=30),status=AppointmentStatus.COMPLETED)
        await db.flush()
        line = row(AppointmentService,branch_id=a.id,appointment_id=appointment.id,branch_service_id=rate.id,
            quantity=2,duration_minutes=30,unit_price=400,scheduled_start=start,scheduled_end=start+timedelta(minutes=30),status="COMPLETED")
        groups = [
            ["BILLING_CREATE","BILLING_VIEW","APPOINTMENT_VIEW"],
            ["BILLING_CREATE","BILLING_VIEW","BILLING_PRICE_OVERRIDE","BILLING_DISCOUNT","BILLING_TAX_OVERRIDE","BILLING_DEPOSIT_CORRECT","BILLING_REFUND","BILLING_CLOSE","BILLING_POLICY_MANAGE","INVENTORY_ADJUST","PRODUCT_SELL","APPOINTMENT_VIEW"],
            ["BILLING_VIEW"],
        ]
        for user,role,codes in zip((cashier,manager,viewer),roles,groups):
            for code in codes:
                perm = await db.scalar(select(Permission).where(Permission.code==code))
                if not perm:
                    perm=Permission(code=code,name=code,module="BILLING");db.add(perm);await db.flush()
                db.add(RolePermission(role_id=role.id,permission_id=perm.id))
            row(RoleAssignment,user_id=user.id,role_id=role.id,branch_id=a.id)
    def check(condition,label):
        if not condition: raise AssertionError(label)
        passed.append(label)
    def bill(**extra):
        return {"branch_id":str(a.id),"customer_id":str(customer.id),"lines":[{"branch_service_id":str(rate.id),"quantity":1}],
            "idempotency_key":str(uuid4()),**extra}
    base=f"/billing/customers/{customer.id}/deposits"
    async with AsyncClient(transport=ASGITransport(app=app),base_url="http://finance.invalid") as client:
        headers={}
        for name in ("cashier","manager","viewer"):
            response=await client.post("/auth/login",json={"hostname":"finance.invalid","username":name,"password":secret})
            response.raise_for_status()
            headers[name]={"Authorization":"Bearer "+response.json()["access_token"]}
        async def call(method,path,body=None,actor="cashier",expect=200):
            response=await client.request(method,path,json=body,headers=headers[actor])
            if response.status_code != expect:
                raise AssertionError(f"{method} {path}: expected {expect}, got {response.status_code}: {response.text[:500]}")
            return response.json()
        async def post(path,body,actor="cashier",expect=201):
            return await call("POST",path,body,actor,expect)
        raw=bill();raw.pop("idempotency_key")
        await post("/billing/invoices",raw,expect=422)
        check(True,"service-only invoice requires an operation key")
        for change in (
            {"lines":[{"branch_service_id":str(rate.id),"quantity":1,"unit_price":"500"}]},
            {"discount_type":"FIXED","discount_value":"100"},{"tax_rate_percent":"18"},
        ):
            await post("/billing/invoices",bill(**change),expect=403)
        check(True,"ordinary cashier cannot override prices discounts or tax")
        await post(base+f"/adjustment?branch_id={a.id}",{"idempotency_key":str(uuid4()),"amount":"100","reason":"Correction"},expect=403)
        check(True,"ordinary cashier cannot manufacture deposit credit")
        request=bill()
        left,right=await asyncio.gather(post("/billing/invoices",request),post("/billing/invoices",request))
        check(left==right,"concurrent identical invoices return one original result")
        invoice=left
        await post("/billing/invoices",{**request,"notes":"Changed"},expect=409)
        check(True,"invoice key rejects changed intent")
        payment={"idempotency_key":str(uuid4()),"amount":"200","method":"CASH"}
        url=f"/billing/invoices/{invoice['id']}/payments"
        x,y=await asyncio.gather(post(url,payment),post(url,payment))
        check(x==y and x["balance_due"]=="800.00","concurrent duplicate payment records 200 once")
        stored=await call("GET",f"/billing/commands/{payment['idempotency_key']}")
        check(stored["response"]==x,"lost payment response can be recovered by key")
        contenders=await asyncio.gather(*(client.post(url,json={**payment,"idempotency_key":str(uuid4()),"amount":"600"},headers=headers["cashier"]) for _ in range(2)))
        check(sorted(r.status_code for r in contenders)==[201,422],"distinct concurrent payments cannot overpay")
        replay=await post(url,payment)
        check(replay==x,"replay preserves original result after later collection")
        other=await post("/billing/invoices",bill())
        await post(f"/billing/invoices/{other['id']}/payments",payment,expect=409)
        check(True,"payment key cannot be moved to another invoice")
        await post("/billing/invoices",bill(branch_id=str(b.id)),expect=403)
        await call("GET",f"/billing/invoices/{uuid4()}",expect=404)
        check(True,"unassigned branch and unknown invoice remain inaccessible")
        readonly=await call("GET","/billing/context",actor="viewer")
        check([x["id"] for x in readonly["branches"]]==[str(a.id)] and readonly["services"]==[],"view-only invoice workspace loads without create authority")
        receipt={"idempotency_key":str(uuid4()),"amount":"300","method":"UPI","reference":"FIXTURE-UPI"}
        x,y=await asyncio.gather(*(post(base+f"/receipts?branch_id={a.id}",receipt) for _ in range(2)))
        check(x==y and x["currency_code"]=="INR","deposit receipt retries retain tender currency and one credit")
        single_request=bill(deposit_amount="100")
        single=await post("/billing/invoices",single_request)
        check(single["paid_amount"]=="100.00" and single["payments"][0]["method"]=="DEPOSIT",
              "single deposit application persists invoice before its dependent ledger entry")
        replay=await post("/billing/invoices",single_request)
        check(replay==single,"deposit-backed invoice replay does not debit the wallet again")
        contenders=await asyncio.gather(*(client.post("/billing/invoices",json=bill(deposit_amount="150"),headers=headers["cashier"]) for _ in range(2)))
        if sorted(r.status_code for r in contenders)!=[201,422]:
            raise AssertionError("Deposit contenders: "+json.dumps([{"status":r.status_code,"response":r.json()} for r in contenders]))
        check(True,"two desks cannot spend the same customer deposit")
        summary=await call("GET",f"/billing/customers/{customer.id}/account-summary?branch_id={a.id}")
        check(summary["deposit_balance"]=="50.00","deposit application debits liability once")
        correction={"idempotency_key":str(uuid4()),"amount":"-10","reason":"Recorded count correction"}
        x,y=await asyncio.gather(*(post(base+f"/adjustment?branch_id={a.id}",correction,"manager") for _ in range(2)))
        check(x==y and x["deposit_balance"]=="40.00","authorized corrections are idempotent")
        await post(base+f"/adjustment?branch_id={a.id}",{**correction,"idempotency_key":str(uuid4()),"amount":"-41"},"manager",422)
        check(True,"deposit correction cannot create a negative liability")
        await post(base+f"/receipts?branch_id={a.id}",{**receipt,"reference":" "},expect=422)
        check(True,"noncash receipt requires a tender reference")
        appointment_bill=bill(appointment_id=str(appointment.id),lines=[{"branch_service_id":str(rate.id),"appointment_service_id":str(line.id),"quantity":1}])
        await post("/billing/invoices",appointment_bill,expect=422)
        appointment_bill["lines"][0]["quantity"]=2
        appointment_bill["lines"][0]["unit_price"]="399"
        await post("/billing/invoices",appointment_bill,expect=422)
        appointment_bill["lines"][0].pop("unit_price")
        booked=await post("/billing/invoices",appointment_bill)
        check(booked["subtotal"]=="800.00","appointment checkout preserves delivered quantity and agreed price")
        approved=await post("/billing/invoices",bill(discount_type="PERCENT",discount_value="10",tax_rate_percent="18"),"manager")
        check(approved["discount_amount"]=="100.00" and approved["tax_amount"]=="162.00" and approved["total_amount"]=="1062.00","authorized discount and post-discount tax reconcile")
        async with AsyncSessionLocal.begin() as db:
            c=await db.get(Customer,customer.id);c.first_name="Changed"
        historical=await call("GET",f"/billing/invoices/{invoice['id']}")
        check(historical["customer_name"]=="Original","issued invoice retains customer display snapshot")
        async with AsyncSessionLocal() as db:
            rows=(await db.scalars(select(Invoice).where(Invoice.organization_id==org.id))).all()
            for row in rows:
                total=await db.scalar(select(func.coalesce(func.sum(InvoicePayment.amount),0)).where(InvoicePayment.invoice_id==row.id,InvoicePayment.organization_id==org.id))
                if total != row.paid_amount: raise AssertionError("invoice payment projection")
            commands=await db.scalar(select(func.count()).select_from(FinancialCommand).where(FinancialCommand.organization_id==org.id))
            audits=await db.scalar(select(func.count()).select_from(ConfigurationAuditEvent).where(ConfigurationAuditEvent.organization_id==org.id,ConfigurationAuditEvent.action.in_(["INVOICE_CREATED","PAYMENT_RECORDED","DEPOSIT_RECEIVED","DEPOSIT_CORRECTED"])))
            check(commands==audits,"every committed financial intent has one correlated audit event")
            check(all(row.paid_amount+row.transferred_amount<=row.total_amount for row in rows),"ledger sums match paid projections without overpayment")
            check(await db.scalar(select(func.count()).select_from(CustomerDepositTransaction).where(CustomerDepositTransaction.organization_id==org.id,CustomerDepositTransaction.transaction_type=="RECEIPT"))==1,"duplicate deposit receipt did not create a second value entry")
        report=await call("GET",f"/reports/sales-revenue?from_date={date.today()-timedelta(days=1)}&to_date={date.today()+timedelta(days=1)}&branch_id={a.id}")
        check(report["results"][0]["payments_received"]=="800.00","deposit application is excluded from new invoice tender receipts")
        from check_financial_controls import check_controls
        passed.extend(await check_controls(call,post,bill,a,b,customer,org,AsyncSessionLocal,client,headers))
    await engine.dispose()
    return {"status":"pass","cases_passed":len(passed),"cases":passed,"fixtures":"Disposable tenant only"}


if __name__=="__main__":
    print(json.dumps(asyncio.run(run()),indent=2))
