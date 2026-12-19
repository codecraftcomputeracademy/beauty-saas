"""Actual dashboard API checks. Refuses non-owned rehearsal databases."""
import asyncio
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
from secrets import token_urlsafe
import sys

from check_authorization import validate_environment


async def run():
    marker = validate_environment()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select, text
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
    from app.modules.customer.models.customer import Customer
    from app.modules.scheduling.models.appointment import Appointment
    from app.modules.scheduling.models.walk_in_queue_entry import WalkInQueueEntry
    from app.modules.billing.models.invoice import Invoice
    from app.modules.billing.models.financial_controls import InvoiceCredit
    from app.modules.billing.services.business_day import day_bounds

    passed = []
    def check(condition, label):
        if not condition:
            raise AssertionError(label)
        passed.append(label)
    secret = token_urlsafe(24)
    day = date(2026, 3, 8)  # New York DST spring-forward day.
    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id', true)")) != marker:
            raise RuntimeError("Disposable database ownership marker mismatch")
        org = Organization(client_id=marker, code=marker, name="Dashboard", slug=marker,
                           hostname="dashboard.invalid", validity_until=date.today()+timedelta(days=30))
        foreign = Organization(client_id=marker+"x", code=marker+"x", name="Foreign", slug=marker+"x",
                               hostname="foreign.invalid", validity_until=date.today()+timedelta(days=30))
        db.add_all([org, foreign])
        await db.flush()
        def row(model, **fields):
            item = model(organization_id=org.id, **fields)
            db.add(item)
            return item
        a = row(Branch, code="A", name="A", timezone="America/New_York", currency_code="USD")
        b = row(Branch, code="B", name="B", timezone="Asia/Kolkata", currency_code="INR")
        c = row(Branch, code="C", name="Unassigned", timezone="UTC")
        other = Branch(organization_id=foreign.id, code="F", name="Foreign", timezone="UTC")
        db.add(other)
        desk = row(User, username="desk", password_hash=hash_password(secret))
        viewer = row(User, username="visits", password_hash=hash_password(secret))
        cashier = row(User, username="cashier", password_hash=hash_password(secret))
        customer = row(Customer, customer_code="C", first_name="Synthetic", display_name="Test guest")
        both = row(Role, code="BOTH", name="Both", role_type="CUSTOM")
        visits = row(Role, code="VISITS", name="Visits", role_type="CUSTOM")
        money = row(Role, code="MONEY", name="Money", role_type="CUSTOM")
        await db.flush()
        for code, roles in (("APPOINTMENT_VIEW", (both, visits)), ("BILLING_VIEW", (both, money))):
            permission = await db.scalar(select(Permission).where(Permission.code == code))
            if permission is None:
                permission = Permission(code=code, name=code, module="TEST")
                db.add(permission)
                await db.flush()
            for role in roles:
                db.add(RolePermission(role_id=role.id, permission_id=permission.id))
        for user, branch, role in ((desk,a,both),(desk,b,both),(viewer,a,visits),(cashier,a,money)):
            row(RoleAssignment, user_id=user.id, branch_id=branch.id, role_id=role.id)
        start, end = day_bounds(a, day)
        check((end-start).total_seconds() == 23*3600, "branch day respects DST rather than fixed 24 hours")
        number = 0
        def visit(status="BOOKED", at=None, source="APPOINTMENT", branch=None):
            nonlocal number
            number += 1
            at = at or start
            return row(Appointment, branch_id=(branch or a).id, customer_id=customer.id,
                       appointment_number=f"APT-{number}", scheduled_start=at,
                       scheduled_end=at+timedelta(minutes=15), status=status, booking_source=source)
        for _ in range(501):
            visit()
        progress = visit("IN_PROGRESS", source="WALK_IN")
        completed = visit("COMPLETED")
        for state in ("DRAFT", "CANCELLED", "NO_SHOW"):
            visit(state)
        visit(at=end)  # Exclusive upper boundary.
        old = visit(at=start-timedelta(seconds=1), source="WALK_IN")
        visit(branch=b)
        await db.flush()
        for n, target in enumerate((old, old, progress), 1):
            row(WalkInQueueEntry, branch_id=a.id, customer_id=customer.id, appointment_id=target.id,
                queue_number=n, status="WAITING", arrived_at=start-timedelta(minutes=30))
        def bill(branch, amount, when, code):
            return row(Invoice, branch_id=branch.id, customer_id=customer.id, invoice_number=code,
                       customer_name_snapshot="Issued guest", currency_code=branch.currency_code,
                       subtotal=Decimal(amount), total_amount=Decimal(amount), paid_amount=Decimal(0),
                       tax_amount=Decimal(0), created_by_user_id=desk.id, created_at=when)
        old_bill = bill(a, "100", start-timedelta(days=50), "OLD")
        bill(a, "200", start, "NEW")
        bill(b, "999", start, "OTHER-CURRENCY")
        await db.flush()
        old_bill.credited_amount = Decimal("25")
        row(InvoiceCredit, branch_id=a.id, invoice_id=old_bill.id, kind="CREDIT", amount=Decimal("25"),
            tax_amount=Decimal(0), currency_code="USD", reason="Synthetic prior-sale credit",
            actor_user_id=desk.id, created_at=start+timedelta(hours=2))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://dashboard.invalid") as client:
        async def login(user):
            res = await client.post("/auth/login", json={"hostname":"dashboard.invalid","username":user,"password":secret})
            res.raise_for_status()
            client.headers["Authorization"] = "Bearer " + res.json()["access_token"]
        async def get(path, status=200):
            res = await client.get(path)
            check(res.status_code == status, f"GET {path.split('?')[0]} status {status}")
            if res.status_code != status:
                raise AssertionError(res.text)
            return res.json()
        query = f"?branch_id={a.id}&business_date={day}"
        await login("desk")
        ctx = await get("/dashboard/context")
        check({x["id"] for x in ctx["branches"]} == {str(a.id),str(b.id)}, "context excludes unassigned and foreign branches")
        check({x["currency_code"] for x in ctx["branches"]} == {"USD","INR"}, "context retains distinct branch currencies")
        ops = await get("/dashboard/operations"+query)
        check(ops["metrics"]["visits"] == 503 and ops["metrics"]["expected"] == 501, "exact totals exceed list cap and exclude boundary drafts cancellations and no-shows")
        check(ops["metrics"]["walk_ins"] == 1 and ops["metrics"]["in_progress"] == 1, "linked walk-in counted once as canonical visit")
        check(ops["current_queue"]["waiting"] == 1, "current queue includes earlier arrivals deduplicates links and excludes stale in-service entry")
        check(len(ops["work"]) == 30 and ops["work_total"] == 502, "bounded work list has independent exact total")
        check(str(progress.id) == ops["work"][0]["id"], "active service precedes unarrived bookings")
        check(ops["metrics"]["awaiting_checkout"] == 0, "unbillable completed visit is not offered checkout")
        fin = await get("/dashboard/finance"+query)
        check(fin["currency_code"] == "USD" and fin["summary"]["net_invoiced_total"] == "175.00", "own-currency sales subtract current-date credits of earlier sales")
        check(fin["outstanding_count"] == 2 and Decimal(fin["summary"]["outstanding_balance_as_of_now"]) == Decimal("275"), "older outstanding debt includes credits")
        check(fin["outstanding"][0]["id"] == str(old_bill.id), "oldest debt drilldown retains invoice identity")
        report = await get(f"/reports/sales-revenue?branch_id={a.id}&from_date={day}&to_date={day}")
        check(fin["summary"] == report["results"][0], "dashboard finance matches governed report exactly")
        focused = await get(f"/appointments?branch_id={a.id}&appointment_id={completed.id}")
        check(len(focused) == 1 and focused[0]["id"] == str(completed.id), "visit handoff works beyond list cap")
        for branch in (c,other):
            await get(f"/dashboard/operations?branch_id={branch.id}&business_date={day}", 403)
            await get(f"/dashboard/finance?branch_id={branch.id}&business_date={day}", 403)
        await login("visits")
        await get("/dashboard/operations"+query)
        await get("/dashboard/finance"+query,403)
        await login("cashier")
        await get("/dashboard/finance"+query)
        await get("/dashboard/operations"+query,403)
        await get(f"/dashboard/finance?branch_id={a.id}&business_date=invalid",422)
    await engine.dispose()
    return {"status":"pass","cases_passed":len(passed),"cases":passed,
            "fixtures":"Synthetic tenants committed only inside owned disposable database"}

if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
