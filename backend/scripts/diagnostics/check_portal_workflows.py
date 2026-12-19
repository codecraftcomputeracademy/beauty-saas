"""Real customer booking and owned-record acceptance in an owned disposable DB."""
import asyncio
from datetime import date, datetime, time, timedelta, timezone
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
    from sqlalchemy import func, select, text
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
    from app.modules.catalog.models.service import Service
    from app.modules.catalog.models.service_category import ServiceCategory
    from app.modules.catalog.models.service_audience import ServiceAudience
    from app.modules.catalog.models.branch_service import BranchService
    from app.modules.catalog.models.branch_service_resource_requirement import BranchServiceResourceRequirement
    from app.modules.customer.models.customer import Customer
    from app.modules.customer.models.portal_account import CustomerPortalAccount as Account
    from app.modules.customer.models.portal_command import CustomerPortalCommand as Command
    from app.modules.customer.portal.service import create_session
    from app.modules.employee.models.employee import Employee
    from app.modules.employee.models.employee_employment import EmployeeEmployment
    from app.modules.employee.models.employee_branch_assignment import EmployeeBranchAssignment
    from app.modules.scheduling.models.employee_work_schedule import EmployeeWorkSchedule
    from app.modules.scheduling.models.resource import Resource
    from app.modules.scheduling.models.resource_work_schedule import ResourceWorkSchedule
    from app.modules.scheduling.models.branch_business_hours import BranchBusinessHours
    from app.modules.scheduling.models.appointment import Appointment
    from app.modules.scheduling.models.appointment_service import AppointmentService
    from app.modules.scheduling.models.appointment_service_employee import AppointmentServiceEmployee
    from app.modules.scheduling.models.appointment_service_resource import AppointmentServiceResource
    from app.modules.scheduling.models.appointment_event import AppointmentEvent
    from app.modules.billing.models.invoice import Invoice, CustomerDepositTransaction
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
    from app.modules.membership.models.account import BenefitAccount
    from app.modules.membership.services.contract_state import account_state
    passed, headers = [], {}
    secret = token_urlsafe(24)
    day = date.today() + timedelta(days=3)
    stamp = datetime.combine(day, time(10), timezone.utc)

    def check(value, label):
        if not value: raise AssertionError(label)
        passed.append(label)

    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id', true)")) != marker:
            raise RuntimeError("Disposable ownership mismatch")
        org = Organization(client_id=marker+"w", code=marker+"w", name="Portal workflows", slug=marker+"w",
            hostname="portal-workflows.invalid", timezone="UTC", validity_until=date.today()+timedelta(days=30))
        foreign = Organization(client_id=marker+"wf", code=marker+"wf", name="Other tenant", slug=marker+"wf",
            hostname="portal-other.invalid", timezone="UTC", validity_until=date.today()+timedelta(days=30))
        db.add_all([org, foreign]); await db.flush()
        def row(model, **fields):
            obj = model(organization_id=org.id, **fields); db.add(obj); return obj
        a = row(Branch, code="A", name="First branch", country_code="IN", timezone="UTC", currency_code="INR")
        b = row(Branch, code="USD", name="Dollar branch", country_code="US", timezone="UTC", currency_code="USD")
        f = Branch(organization_id=foreign.id, code="F", name="Foreign branch", country_code="IN", timezone="UTC", currency_code="INR")
        db.add(f)
        first = row(Customer, customer_code="C1", first_name="First", notes="PRIVATE_CUSTOMER_NOTE")
        second = row(Customer, customer_code="C2", first_name="Second")
        category = row(ServiceCategory, code="TEST", name="Care")
        audience = row(ServiceAudience, code="UNISEX", name="Unisex")
        employee = row(Employee, employee_code="ONE", first_name="Private staff")
        await db.flush()
        row(EmployeeEmployment, employee_id=employee.id, started_on=date.today(), status="ACTIVE")
        service = row(Service, category_id=category.id, service_audience_id=audience.id, code="CUT", name="Haircut", duration_minutes=30)
        room = row(Resource, branch_id=a.id, code="ROOM", name="Private resource", resource_type="ROOM")
        await db.flush()
        bs = row(BranchService, branch_id=a.id, service_id=service.id, price=100, duration_minutes=30)
        usd = row(BranchService, branch_id=b.id, service_id=service.id, price=20, duration_minutes=30)
        row(BranchBusinessHours, branch_id=a.id, day_of_week=day.weekday(), opens_at=time(8), closes_at=time(20))
        row(EmployeeBranchAssignment, employee_id=employee.id, branch_id=a.id, from_date=date.today())
        row(EmployeeWorkSchedule, employee_id=employee.id, branch_id=a.id, day_of_week=day.weekday(),
            starts_at=time(8), ends_at=time(20), break_starts_at=time(13), break_ends_at=time(14))
        row(ResourceWorkSchedule, branch_id=a.id, resource_id=room.id, day_of_week=day.weekday(), starts_at=time(8), ends_at=time(20))
        await db.flush()
        row(BranchServiceResourceRequirement, branch_id=a.id, branch_service_id=bs.id, resource_id=room.id, required_count=1)
        codes = ["APPOINTMENT_VIEW", "APPOINTMENT_CREATE", "APPOINTMENT_UPDATE", "APPOINTMENT_POLICY_MANAGE", "BILLING_CREATE", "BILLING_VIEW"]
        permissions = {p.code:p.id for p in await db.scalars(select(Permission))}
        for code in codes:
            if code not in permissions:
                p = Permission(code=code, name=code, module="TEST"); db.add(p); await db.flush(); permissions[code] = p.id
        users = {}
        for name, grants in (("manager", codes), ("desk", [c for c in codes if c != "APPOINTMENT_POLICY_MANAGE"])):
            user = row(User, username=name, password_hash=hash_password(secret))
            role = row(Role, code=name, name=name, role_type="CUSTOM")
            await db.flush(); users[name] = user
            db.add_all([RolePermission(role_id=role.id, permission_id=permissions[code]) for code in grants])
            row(RoleAssignment, user_id=user.id, role_id=role.id)
        accounts = {}
        for name, customer in (("first", first), ("second", second)):
            account = row(Account, customer_id=customer.id, username=name, password_hash=hash_password(secret),
                recovery_code_hash="f"*64, status="ACTIVE", generation=1, created_by_user_id=users["manager"].id)
            await db.flush(); accounts[name] = account
            headers[name] = {"Authorization": "Bearer " + (await create_session(db, account))["access_token"]}
        # Historical receipts in distinct branch currencies; no fabricated live data.
        row(CustomerDepositTransaction, branch_id=a.id, customer_id=first.id, currency_code="INR", transaction_type="RECEIPT",
            amount=Decimal("40"), method="CASH", reason="PRIVATE_DEPOSIT_REASON", created_by_user_id=users["manager"].id)
        row(CustomerDepositTransaction, branch_id=b.id, customer_id=first.id, currency_code="USD", transaction_type="RECEIPT",
            amount=Decimal("15"), method="CARD", reference="PRIVATE_TENDER", reason="PRIVATE_REASON", created_by_user_id=users["manager"].id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://portal-workflows.invalid") as client:
        for name in users:
            res = await client.post("/auth/login", json={"hostname":"portal-workflows.invalid", "username":name, "password":secret})
            if res.status_code != 200: raise AssertionError("Staff fixture login failed")
            headers[name] = {"Authorization":"Bearer " + res.json()["access_token"]}
        async def call(method, path, body=None, actor="first", expect=200):
            res = await client.request(method, path, json=body, headers=headers[actor])
            if res.status_code != expect:
                raise AssertionError(f"{method} {path}: expected {expect}, got {res.status_code}; {res.text[:400]}")
            return res
        async def policy(values, actor="manager"):
            return await call("PUT", "/appointment-settings", {"branch_id":str(a.id), "settings":values}, actor)
        async def quote(hour, actor="first", appointment=None):
            body = {"branch_id":str(a.id), "service_ids":[str(bs.id)], "local_start":datetime.combine(day,time(hour)).isoformat()}
            if appointment: body.update(appointment_id=appointment["id"], expected_revision=appointment["revision"])
            return (await call("POST", "/portal/availability", body, actor)).json()["options"][0]
        def intent(q):
            return {"operation_key":str(uuid4()), "branch_id":q["branch_id"], "service_ids":[str(bs.id)], "scheduled_start":q["scheduled_start"], "quote_review":q["review"]}

        branches = (await call("GET", "/portal/branches")).json()
        check({r["id"] for r in branches} == {str(a.id),str(b.id)} and not any(r["booking_enabled"] for r in branches), "branch selection is tenant-owned and online booking defaults closed")
        await call("PUT", "/appointment-settings", {"branch_id":str(a.id),"settings":{"customer_booking_enabled":True}}, "desk", 403)
        check(True, "ordinary appointment updates cannot publish customer booking policies")
        await policy({"customer_booking_enabled":True})
        await call("GET", f"/portal/services?branch_id={f.id}", expect=404)
        await call("GET", "/portal/branches", actor="manager", expect=401)
        await call("POST", "/appointments", {"branch_id":str(a.id), "customer_id":str(first.id), "scheduled_start":stamp.isoformat(), "branch_service_id":str(bs.id)}, expect=401)
        check(True, "tenant and staff/customer principal boundaries are enforced")
        for hour in (7,13):
            await call("POST", "/portal/availability", {"branch_id":str(a.id),"service_ids":[str(bs.id)],"local_start":datetime.combine(day,time(hour)).isoformat()}, expect=409)
        check(True, "operating hours and employee breaks constrain customer availability")
        q = await quote(10); body = intent(q)
        results = await asyncio.gather(*(client.post("/portal/appointments",json=body,headers=headers["first"]) for _ in range(2)))
        check([r.status_code for r in results] == [201,201] and results[0].json()==results[1].json(), "concurrent identical booking returns one original receipt")
        visit = results[0].json()
        check((await call("GET", "/portal/commands/"+body["operation_key"])).json()==visit, "lost booking response recovers the original result")
        await call("POST", "/portal/appointments", {**body,"scheduled_start":stamp.replace(hour=11).isoformat()}, expect=409)
        await call("GET", "/portal/appointments/"+visit["id"], actor="second", expect=404)
        await call("GET", "/portal/commands/"+body["operation_key"], actor="second", expect=404)
        check(True, "operation keys bind intent and customer ownership")
        async with AsyncSessionLocal() as db:
            line = await db.scalar(select(AppointmentService).where(AppointmentService.appointment_id==UUID(visit["id"])))
            original_line, original_price = line.id, line.unit_price
            check(await db.scalar(select(func.count()).select_from(AppointmentServiceEmployee).where(AppointmentServiceEmployee.appointment_service_id==line.id))==1
                and await db.scalar(select(func.count()).select_from(AppointmentServiceResource).where(AppointmentServiceResource.appointment_service_id==line.id))==1,
                "online visit reserves real employee and required room")
        q = await quote(11, appointment=visit); move = {**intent(q),"expected_revision":visit["revision"]}
        changed = (await call("POST", "/portal/appointments/"+visit["id"]+"/reschedule", move)).json()
        await call("POST", "/portal/appointments/"+visit["id"]+"/cancel", {"operation_key":str(uuid4()),"expected_revision":visit["revision"],"reason":"Stale browser review"}, expect=409)
        check((await call("POST", "/portal/appointments/"+visit["id"]+"/reschedule", move)).json()==changed, "reschedule retries preserve original result and stale reviews cannot cancel")
        async with AsyncSessionLocal() as db:
            line = await db.get(AppointmentService, original_line)
            check(line.unit_price==original_price and line.quantity==1, "reschedule retains service identity quantity and agreed price")
        cancel_body = {"operation_key":str(uuid4()),"expected_revision":changed["revision"],"reason":"Customer no longer attending"}
        cancelled = (await call("POST", "/portal/appointments/"+visit["id"]+"/cancel",cancel_body)).json()
        check(cancelled["status"]=="CANCELLED" and (await call("POST", "/portal/appointments/"+visit["id"]+"/cancel",cancel_body)).json()==cancelled,
            "cancellation releases reservation and replays once")
        # Different customers must contend for the same actual employee and room.
        one, two = intent(await quote(12)), intent(await quote(12,"second"))
        results = await asyncio.gather(client.post("/portal/appointments",json=one,headers=headers["first"]),client.post("/portal/appointments",json=two,headers=headers["second"]))
        check(sorted(r.status_code for r in results)==[201,409], "concurrent customers cannot reserve the same capacity")
        q = await quote(15); customer_body = intent(q)
        staff_body = {"branch_id":str(a.id),"customer_id":str(second.id),"scheduled_start":q["scheduled_start"],"services":[{"branch_service_id":str(bs.id),"employee_ids":[str(employee.id)],"resource_ids":[str(room.id)]}]}
        results = await asyncio.gather(client.post("/portal/appointments",json=customer_body,headers=headers["first"]),client.post("/appointments",json=staff_body,headers=headers["desk"]))
        check(sorted(r.status_code for r in results)==[201,409], "staff and customer bookings use the same allocation locks")
        q = await quote(16); stale = intent(q)
        await policy({"cancellation_cutoff_minutes":180})
        await call("POST", "/portal/appointments",stale,expect=409)
        check(True, "changed policy invalidates a previously reviewed booking quote")
        q = await quote(16); stale = intent(q)
        await policy({"customer_booking_enabled":False})
        await call("POST", "/portal/appointments",stale,expect=409)
        check(True, "closing online booking takes effect before a new command commits")
        await policy({"customer_booking_enabled":True,"confirmation_mode":"MANUAL_APPROVAL"})
        manual = (await call("POST", "/portal/appointments",intent(await quote(17)),expect=201)).json()
        check(manual["status"]=="BOOKED", "manual confirmation remains visibly pending for customer bookings")
        await policy({"customer_booking_enabled":False})
        await call("POST", "/portal/appointments/"+manual["id"]+"/cancel",{"operation_key":str(uuid4()),"expected_revision":manual["revision"],"reason":"Cancel existing reservation"})
        check(True, "stopping new online bookings does not prevent eligible existing cancellation")
        async def bill(customer, branch, rate, amount):
            return (await call("POST", "/billing/invoices", {"idempotency_key":str(uuid4()),"branch_id":str(branch.id),"customer_id":str(customer.id),
                "lines":[{"branch_service_id":str(rate.id),"quantity":1,"notes":"PRIVATE_LINE_NOTE"}],"notes":"PRIVATE_INVOICE_NOTE",
                "payments":[{"amount":amount,"method":"CARD","reference":"PRIVATE_CARD_REFERENCE"}]},"manager",201)).json()
        own = await bill(first,a,bs,"20"); other = await bill(second,a,bs,"10"); dollar = await bill(first,b,usd,"5")
        receipt = await call("GET", "/portal/invoices/"+own["id"])
        check(receipt.json()["balance_due"]=="80.00" and receipt.json()["customer_name"]=="First" and receipt.headers["cache-control"]=="no-store"
            and "PRIVATE_" not in receipt.text and "employee_id" not in receipt.text and "received_by_user_id" not in receipt.text,
            "receipt retains original customer and amounts without internal notes references or staff identifiers")
        await call("GET", "/portal/invoices/"+other["id"],expect=404)
        await call("POST", "/billing/invoices/"+own["id"]+"/payments",{"idempotency_key":str(uuid4()),"amount":"1","method":"CASH"},expect=401)
        check(True, "customer cannot view another person's bill or manufacture a payment")
        balance = (await call("GET", "/portal/balances")).json()["items"]
        check({(r["currency_code"],r["outstanding"],r["deposit"]) for r in balance}=={("INR","80.00","40.00"),("USD","15.00","15.00")},
            "own receivables and deposits remain separated by branch and currency")
        deposits = await call("GET", "/portal/deposits")
        check(deposits.json()["total"]==2 and "PRIVATE_" not in deposits.text, "deposit history is allowlisted and independently paginated")
        for path in ("/portal/invoices", "/portal/appointments", "/portal/deposits"):
            page1 = (await call("GET",path+"?limit=1")).json(); page2=(await call("GET",path+"?limit=1&offset=1")).json()
            check(page1["total"]==page2["total"] and page1["items"][0]["id"]!=page2["items"][0]["id"], "stable own pagination: "+path)
        # The preceding benefit rehearsal created paid, cancelled, paused and used contracts through actual APIs.
        async with AsyncSessionLocal.begin() as db:
            benefit_org = await db.scalar(select(Organization).where(Organization.hostname=="plans.invalid"))
            if benefit_org is None: raise AssertionError("Run benefit workflow rehearsal before owned benefit reads")
            benefit_customer = await db.scalar(select(Customer).where(Customer.organization_id==benefit_org.id,Customer.customer_code=="C1"))
            owner = await db.scalar(select(User).where(User.organization_id==benefit_org.id,User.username=="manager"))
            account = Account(organization_id=benefit_org.id,customer_id=benefit_customer.id,username="portal-benefits",
                password_hash=hash_password(secret),recovery_code_hash="e"*64,status="ACTIVE",generation=1,created_by_user_id=owner.id)
            db.add(account);await db.flush()
            benefit_header={"Authorization":"Bearer "+(await create_session(db,account))["access_token"]}
            expected={}
            for contract in await db.scalars(select(BenefitAccount).where(BenefitAccount.organization_id==benefit_org.id,BenefitAccount.customer_id==benefit_customer.id)):
                billrow=await db.get(Invoice,contract.purchase_invoice_id)
                state=await account_state(db,contract,billrow,datetime.now(timezone.utc))
                expected[str(contract.id)]=(state["status"],sum(x["quantity"] for x in state["components"].values()))
        result=await client.get("http://plans.invalid/portal/benefits?limit=50",headers=benefit_header)
        check(result.status_code==200 and result.json()["total"]==len(expected) and
            {r["id"]:(r["status"],sum(x["remaining_quantity"] for x in r["components"])) for r in result.json()["items"]}==expected,
            "customer benefit status and remaining visits match existing paid and corrected contract projections")
        check("rules" not in result.text and "actor_user_id" not in result.text and "terms" not in result.text,
            "benefit reads omit administrative terms and audit actors")
        async with AsyncSessionLocal() as db:
            commands=list(await db.scalars(select(Command).where(Command.organization_id==org.id)))
            events=list(await db.scalars(select(ConfigurationAuditEvent).where(ConfigurationAuditEvent.organization_id==org.id,
                ConfigurationAuditEvent.action.like("CUSTOMER_APPOINTMENT_%"))))
            check(len(commands)==len(events) and all(x.actor_customer_account_id and x.details.get("request_id") for x in events),
                "each committed customer command has a correlated customer audit actor")
            check(await db.scalar(select(func.count()).select_from(AppointmentEvent).where(AppointmentEvent.organization_id==org.id,
                AppointmentEvent.created_by_customer_account_id.is_not(None)))==len(commands), "appointment events retain customer actors without fabricated staff")
        for statement in ("UPDATE customer_portal_commands SET kind='CANCEL' WHERE organization_id=:org", "DELETE FROM customer_portal_commands WHERE organization_id=:org"):
            async with AsyncSessionLocal() as db:
                try:
                    await db.execute(text(statement),{"org":org.id}); await db.flush()
                except DBAPIError:
                    await db.rollback()
                else: raise AssertionError("Posted customer command evidence was mutable")
        check(True,"PostgreSQL protects retained customer command evidence")
    await engine.dispose()
    return {"status":"pass","cases_passed":len(passed),"cases":passed,"fixtures":"Synthetic customers only in owned disposable PostgreSQL"}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()),indent=2))
