"""Exercise actual salon endpoints and concurrent transactions with disposable records only."""
import asyncio
from datetime import date, datetime, time, timedelta, timezone
import json
from pathlib import Path
from secrets import token_urlsafe
import sys
from unittest.mock import patch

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
    from app.modules.catalog.models.service import Service
    from app.modules.catalog.models.service_category import ServiceCategory
    from app.modules.catalog.models.service_audience import ServiceAudience
    from app.modules.catalog.models.branch_service import BranchService
    from app.modules.catalog.models.branch_service_resource_requirement import BranchServiceResourceRequirement
    from app.modules.catalog.models.service_skill_requirement import ServiceSkillRequirement
    from app.modules.catalog.models.skill import Skill
    from app.modules.customer.models.customer import Customer
    from app.modules.employee.models.employee import Employee
    from app.modules.employee.models.employee_employment import EmployeeEmployment
    from app.modules.employee.models.employee_skill import EmployeeSkill
    from app.modules.employee.models.employee_branch_assignment import EmployeeBranchAssignment
    from app.modules.scheduling.models.employee_work_schedule import EmployeeWorkSchedule
    from app.modules.scheduling.models.resource import Resource
    from app.modules.scheduling.models.resource_work_schedule import ResourceWorkSchedule
    from app.modules.scheduling.models.branch_business_hours import BranchBusinessHours

    passed = []
    secret = token_urlsafe(24)
    scheduled = datetime.combine(date.today() + timedelta(days=2), time(10), timezone.utc)
    # Fix the walk-in arrival clock to avoid a midnight boundary during unattended rehearsals.
    arrival = scheduled.replace(hour=8)

    class ArrivalClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return arrival.astimezone(tz) if tz else arrival.replace(tzinfo=None)

    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id', true)")) != marker:
            raise RuntimeError("Disposable database ownership marker mismatch")
        org = Organization(client_id=marker, code=marker, name="Front desk", slug=marker, hostname="front-desk.invalid",
                           validity_until=date.today()+timedelta(days=30))
        db.add(org)
        await db.flush()
        tenant = org.id
        def row(model, **fields):
            item = model(organization_id=tenant, **fields)
            db.add(item)
            return item
        a, b = [row(Branch, code=n, name=n, timezone="UTC") for n in ("A","B")]
        customer = row(Customer, customer_code="C1", first_name="Fixture")
        category = row(ServiceCategory, code="TEST", name="Fixture")
        audience = row(ServiceAudience, code="UNISEX", name="Unisex")
        employees = [row(Employee, employee_code=n, first_name=n) for n in ("One","Two","Three")]
        skill = row(Skill, code="PAIR", name="Pair skill")
        operator = row(User, username="desk", password_hash=hash_password(secret))
        delegate = row(Role, code="DESK", name="Desk", role_type="CUSTOM")
        await db.flush()
        for employee in employees:
            row(EmployeeEmployment, employee_id=employee.id, started_on=date.today(), status="ACTIVE")
        plain, pair = [row(Service, category_id=category.id, service_audience_id=audience.id, code=n, name=n,
                           duration_minutes=15) for n in ("Plain","Pair")]
        room = row(Resource, branch_id=a.id, code="R", name="Room", resource_type="ROOM")
        await db.flush()
        rates = {}
        for branch in (a,b):
            for svc in (plain,pair):
                rates[branch.id,svc.id] = row(BranchService, branch_id=branch.id, service_id=svc.id, price=100, duration_minutes=15)
            row(BranchBusinessHours, branch_id=branch.id, day_of_week=scheduled.weekday(), opens_at=time(0), closes_at=time(23,59))
            for employee in employees:
                row(EmployeeBranchAssignment, employee_id=employee.id, branch_id=branch.id, from_date=date.today())
                row(EmployeeWorkSchedule, employee_id=employee.id, branch_id=branch.id, day_of_week=scheduled.weekday(),
                    starts_at=time(0), ends_at=time(23,59), break_starts_at=time(13), break_ends_at=time(14))
        row(ResourceWorkSchedule, branch_id=a.id, resource_id=room.id, day_of_week=scheduled.weekday(), starts_at=time(0), ends_at=time(23,59))
        row(ServiceSkillRequirement, service_id=pair.id, skill_id=skill.id, required_count=2)
        for e in employees:
            row(EmployeeSkill, employee_id=e.id, skill_id=skill.id, from_date=date.today())
        await db.flush()
        row(BranchServiceResourceRequirement, branch_id=a.id, branch_service_id=rates[a.id,pair.id].id, resource_id=room.id, required_count=1)
        for code in ("APPOINTMENT_VIEW","APPOINTMENT_CREATE","APPOINTMENT_UPDATE","BILLING_CREATE"):
            permission = await db.scalar(select(Permission).where(Permission.code==code))
            if not permission:
                permission = Permission(code=code, name=code, module="TEST")
                db.add(permission)
                await db.flush()
            db.add(RolePermission(role_id=delegate.id, permission_id=permission.id))
        for branch in (a,b):
            row(RoleAssignment, user_id=operator.id, role_id=delegate.id, branch_id=branch.id)

    def line(branch, staff=(), resources=(), service=None):
        return {"branch_service_id":str(rates[branch.id,(service or plain).id].id),
                "employee_ids":[str(x.id) for x in staff], "resource_ids":[str(x.id) for x in resources]}
    def booking(branch, start, lines):
        return {"branch_id":str(branch.id), "customer_id":str(customer.id), "scheduled_start":start.isoformat(), "services":lines}
    def check(condition, label):
        if not condition:
            raise AssertionError(label)
        passed.append(label)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://front-desk.invalid") as client:
        response = await client.post("/auth/login", json={"hostname":"front-desk.invalid","username":"desk","password":secret})
        response.raise_for_status()
        client.headers["Authorization"] = "Bearer " + response.json()["access_token"]
        async def request(method, url, data=None, status=200):
            res = await client.request(method,url,json=data)
            if res.status_code != status:
                raise AssertionError(f"{method} {url} expected {status}, got {res.status_code}: {res.text[:350]}")
            return res.json()
        def book(branch, start, lines, status=201):
            return request("POST","/appointments",booking(branch,start,lines),status)
        one,two,three = employees
        visit = await book(a,scheduled,[line(a,[one,two],[room],pair),line(a,[one])])
        base = "/appointments/" + visit["id"]
        first = base + "/services/" + visit["services"][0]["id"]
        await request("PATCH",base+"/status",{"status":"CHECKED_IN"})
        await book(b,scheduled,[line(b,[one])],409)
        await book(a,scheduled,[line(a,resources=[room])],409)
        check(True,"checked-in visit blocks staff across branches and rooms at the assigned branch")
        await request("PUT",first+"/employees",{"employee_ids":[]},409)
        allocated = await request("PUT",first+"/employees",{"employee_ids":[str(one.id),str(three.id)]})
        check(len(allocated["services"][0]["employees"])==2 and len(allocated["services"][0]["resources"])==1,
              "complete replacement team validated with retained required room")
        await request("PATCH",first+"/status",{"status":"IN_PROGRESS"})
        await request("PATCH",first+"/status",{"status":"COMPLETED"})
        await book(b,scheduled,[line(b,[one])])
        await book(a,scheduled,[line(a,resources=[room])])
        await book(b,scheduled+timedelta(minutes=15),[line(b,[one])],409)
        await book(b,scheduled+timedelta(minutes=30),[line(b,[one])])
        check(True,"completed line releases capacity while a pending adjacent line remains reserved")
        await request("PATCH",base+"/close",{},409)
        await request("PATCH",base+"/services/"+visit["services"][1]["id"]+"/status",{"status":"SKIPPED","skipped_reason":"Customer declined"})
        await request("PATCH",base+"/close",{})
        await request("PATCH",base+"/close",{})
        checkout = await request("GET","/billing"+base+"/checkout-context")
        check([x["appointment_service_id"] for x in checkout["services"]]==[visit["services"][0]["id"]], "checkout receives only the completed service")
        await book(a,scheduled.replace(hour=13),[line(a,[one])],409)
        check(True,"configured employee break blocks booking")
        slot = scheduled.replace(hour=15)
        results = await asyncio.gather(*[client.post("/appointments",json=booking(branch,slot,[line(branch,[one]),line(branch,[two])] if branch==a else [line(branch,[two]),line(branch,[one])])) for branch in (a,b)])
        # Opposite ordering uses adjacent non-overlapping segments, so both can be committed.
        check(all(x.status_code==201 for x in results),"opposite multi-line lock orders finish with compatible adjacent allocations")
        race = await asyncio.gather(*[client.post("/appointments",json=booking(branch,slot+timedelta(hours=1),[line(branch,[one])])) for branch in (a,b)])
        check(sorted(x.status_code for x in race)==[201,409],"concurrent cross-branch contenders reserve the employee once")

        walk = {"branch_id":str(a.id), "customer_id":str(customer.id), "services":[line(a)]}
        with patch("app.modules.scheduling.api.appointment_operations.datetime", ArrivalClock):
            entries = await asyncio.gather(*(request("POST","/walk-ins",walk,201) for _ in range(2)))
            allocated_walk = await request("POST","/walk-ins",{**walk,"services":[line(a,[one])]},201)
        check(len({x["queue_number"] for x in entries})==2,"simultaneous arrivals receive distinct queue numbers")
        entry = entries[0]
        queue = "/walk-ins/"+entry["id"]
        walk_visit = "/appointments/"+entry["appointment"]["id"]
        service = walk_visit+"/services/"+entry["appointment"]["services"][0]["id"]
        changed = await request("PATCH",queue,{"status":"WAITING","priority":1})
        check(changed["priority"]==1 and changed["status"]=="WAITING","priority change preserves queue state")
        await request("PATCH",queue,{"status":"IN_SERVICE"},409)
        await request("PUT",service+"/employees",{"employee_ids":[str(two.id)]})
        await request("PATCH",service+"/status",{"status":"IN_PROGRESS"})
        await request("PATCH",service+"/status",{"status":"COMPLETED"})
        await request("PATCH",walk_visit+"/close",{})
        walk_history = await request("GET","/walk-ins?branch_id="+str(a.id))
        check(next(x for x in walk_history if x["id"]==entry["id"])["status"]=="COMPLETED","calendar completion also closes the linked walk-in")
        check(len((await request("GET","/billing"+walk_visit+"/checkout-context"))["services"])==1,"walk-in reaches the existing checkout handoff")
        converted = await request("POST","/walk-ins/"+allocated_walk["id"]+"/convert",{"scheduled_start":(arrival+timedelta(minutes=5)).isoformat()})
        check(converted["status"]=="CONVERTED" and converted["appointment"]["id"]==allocated_walk["appointment"]["id"],
              "conversion moves the same visit across its own reservation")
        target = entries[1]
        target_base = "/appointments/"+target["appointment"]["id"]
        changes = await asyncio.gather(client.patch(target_base+"/status",json={"status":"CANCELLED"}),
                                      client.post("/walk-ins/"+target["id"]+"/convert",json={"scheduled_start":slot.isoformat()}))
        final = next(x for x in await request("GET","/walk-ins?branch_id="+str(a.id)) if x["id"]==target["id"])
        check(all(x.status_code in {200,409} for x in changes) and final["status"] in {"CANCELLED","CONVERTED"}
              and final["appointment"]["status"]=="CANCELLED","concurrent cancel and convert preserve a consistent visit and queue history")
    await engine.dispose()
    return {"status":"pass","cases":passed,"cases_passed":len(passed)}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
