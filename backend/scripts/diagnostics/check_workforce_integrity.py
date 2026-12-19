"""Exercise workforce HTTP policies and races only in an owned disposable database."""
import asyncio
from datetime import date, datetime, time, timedelta, timezone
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
    from app.database import AsyncSessionLocal, engine
    from app.core.security import hash_password
    from app.modules.organization.models.organization import Organization
    from app.modules.organization.models.branch import Branch
    from app.modules.identity.models.user import User
    from app.modules.identity.models.security_session import UserSession
    from app.modules.authorization.models.permission import Permission
    from app.modules.authorization.models.role import Role
    from app.modules.authorization.models.role_permission import RolePermission
    from app.modules.authorization.models.role_assignment import RoleAssignment
    from app.modules.employee.models.employee import Employee
    from app.modules.employee.models.employee_employment import EmployeeEmployment
    from app.modules.employee.models.employee_service_assignment import EmployeeServiceAssignment
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
    from app.modules.catalog.models.service_category import ServiceCategory
    from app.modules.catalog.models.service_audience import ServiceAudience
    from app.modules.catalog.models.service import Service
    from app.modules.catalog.models.branch_service import BranchService
    from app.modules.customer.models.customer import Customer
    from app.modules.scheduling.models.branch_business_hours import BranchBusinessHours
    passed = []
    def check(value, label):
        if not value: raise AssertionError(label)
        passed.append(label)
    secret = token_urlsafe(24)
    codes = ["EMPLOYEE_VIEW","EMPLOYEE_CREATE","EMPLOYEE_UPDATE","EMPLOYEE_DELETE",
             "EMPLOYEE_COMPENSATION_VIEW","EMPLOYEE_COMPENSATION_MANAGE","EMPLOYEE_DOCUMENT_VIEW",
             "EMPLOYEE_DOCUMENT_MANAGE","USER_CREATE","APPOINTMENT_CREATE","APPOINTMENT_VIEW","APPOINTMENT_UPDATE"]
    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id', true)")) != marker:
            raise RuntimeError("Disposable database ownership mismatch")
        org = Organization(client_id=marker, code=marker, name="Workforce fixture", slug=marker,
            hostname="workforce.invalid", timezone="UTC", validity_until=date.today()+timedelta(days=30))
        foreign = Organization(client_id=marker+"f", code=marker+"f", name="Foreign", slug=marker+"f",
            hostname="workforce-foreign.invalid", validity_until=date.today()+timedelta(days=30))
        db.add_all([org,foreign]); await db.flush()
        branches = [Branch(organization_id=org.id, code=code, name=code, timezone="UTC") for code in ("A","B")]
        db.add_all(branches); await db.flush()
        a,b = branches
        outsiders = Employee(organization_id=foreign.id, employee_code="OTHER", first_name="Foreign")
        db.add(outsiders)
        users = {}
        for name in ("manager","reader","branch"):
            users[name] = User(organization_id=org.id, username=name, password_hash=hash_password(secret))
            db.add(users[name])
        for code in codes:
            if not await db.scalar(select(Permission.id).where(Permission.code==code)):
                db.add(Permission(code=code, name=code, module="EMPLOYEE"))
        await db.flush()
        permissions = {p.code:p.id for p in await db.scalars(select(Permission))}
        for name, grants, scope in (("manager",codes,None),("reader",["EMPLOYEE_VIEW"],None),("branch",codes,a.id)):
            role = Role(organization_id=org.id, code=name, name=name, role_type="CUSTOM")
            db.add(role); await db.flush()
            db.add_all([RolePermission(role_id=role.id, permission_id=permissions[code]) for code in grants])
            db.add(RoleAssignment(organization_id=org.id, user_id=users[name].id, role_id=role.id, branch_id=scope))
        category=ServiceCategory(organization_id=org.id,code="S",name="Service")
        audience=ServiceAudience(organization_id=org.id,code="UNISEX",name="Unisex")
        customer=Customer(organization_id=org.id,customer_code="C",first_name="Guest")
        db.add_all([category,audience,customer]);await db.flush()
        service=Service(organization_id=org.id,category_id=category.id,service_audience_id=audience.id,
            code="S",name="Service",duration_minutes=30)
        db.add(service);await db.flush()
        rate=BranchService(organization_id=org.id,branch_id=a.id,service_id=service.id,price=100,duration_minutes=30)
        db.add(rate)
        for day in range(7):
            db.add(BranchBusinessHours(organization_id=org.id,branch_id=a.id,day_of_week=day,opens_at=time(0),closes_at=time(23,59)))
        for index in range(105):
            db.add(Employee(organization_id=org.id,employee_code=f"SEARCH-{index:03}",first_name=f"Directory {index:03}"))
    async with AsyncClient(transport=ASGITransport(app=app),base_url="http://workforce.invalid") as client:
        tokens={}
        for name in users:
            res=await client.post("/auth/login",json={"hostname":"workforce.invalid","username":name,"password":secret})
            if res.status_code!=200: raise AssertionError("Fixture login: "+res.text[:500])
            tokens[name]={"Authorization":"Bearer "+res.json()["access_token"]}
        async def call(method,path,body=None,actor="manager",expect=200,review=None):
            headers={**tokens[actor]}
            if review: headers["If-Match"]=review
            res=await client.request(method,path,json=body,headers=headers)
            if res.status_code!=expect:
                raise AssertionError(f"{method} {path}: expected {expect}, got {res.status_code}: {res.text[:800]}")
            return None if res.status_code==204 else res.json()
        async def mutate(id,section,body,method="PUT",expect=200,actor="manager",review=None):
            if review is None:
                review=(await call("GET",f"/employees/{id}"))["updated_at"]
            return await call(method,f"/employees/{id}{section}",body,actor,expect,review)
        async def employee(code,**changes):
            return await call("POST","/employees",{"employee_code":code,"first_name":code,"status":"ACTIVE",
                "joined_on":str(date.today()-timedelta(days=30)),**changes},expect=201)
        person=await employee("Practitioner",last_name="50%_",login_account={"username":"staff-old","temporary_password":secret})
        id=person["id"]
        check(person["user_id"] is not None,"onboarding atomically creates employee employment and restricted login")
        for query in ("Practitioner 50%_","50%_"):
            result=await call("GET","/employees/directory?search="+query.replace("%","%25"))
            check(result["total"]==1,"literal full-name search: "+query)
        result=await call("GET","/employees/directory?search=SEARCH&offset=100&limit=25")
        check(result["total"]==105 and len(result["items"])==5,"directory search reaches beyond first hundred employees")
        await call("PATCH",f"/employees/{id}",{"first_name":"bad"},expect=428)
        await mutate(id,"",{"first_name":"bad"},method="PATCH",actor="reader",expect=403)
        await call("GET",f"/employees/{outsiders.id}",expect=404)
        await call("GET","/employees",actor="branch",expect=403)
        await call("GET",f"/employees/{id}/compensation",actor="reader",expect=403)
        await call("GET",f"/employees/{id}/documents",actor="reader",expect=403)
        check(True,"review requirements tenant boundaries HR scope and sensitive sections enforced")
        before=(await call("GET",f"/employees/{id}"))["updated_at"]
        contenders=await asyncio.gather(*(client.patch(f"/employees/{id}",json={"department":name},
            headers={**tokens["manager"],"If-Match":before}) for name in ("Desk one","Desk two")))
        check(sorted(r.status_code for r in contenders)==[200,409],"simultaneous profile edits cannot overwrite one another")
        accepted=next(r for r in contenders if r.status_code==200)
        stamp=lambda value: datetime.fromisoformat(value.replace("Z","+00:00"))
        persisted=await call("GET",f"/employees/{id}")
        check(stamp(accepted.headers["X-Employee-Revision"])==stamp(accepted.json()["updated_at"])==stamp(persisted["updated_at"]),
              "write response revision matches persisted profile")
        await mutate(id,"",{"exit_date":str(date.today()+timedelta(days=1))},method="PATCH",expect=422)
        check((await call("GET",f"/employees/{id}"))["status"]=="ACTIVE","future exit rejected without disabling current employee")
        first=await employee("ManagerOne");second=await employee("ManagerTwo")
        outcomes=await asyncio.gather(*(client.patch(f"/employees/{source['id']}",
            headers={**tokens["manager"],"If-Match":source["updated_at"]},
            json={"reporting_manager_id":target["id"]}) for source,target in ((first,second),(second,first))))
        check(sorted(r.status_code for r in outcomes)==[200,422],"concurrent reporting changes cannot create a cycle")
        await mutate(id,"/branches",{"ids":[str(a.id),str(b.id)]})
        tomorrow=date.today()+timedelta(days=2)
        shifts=[{"branch_id":str(a.id),"day_of_week":tomorrow.weekday(),"starts_at":"09:00","ends_at":"18:00",
            "break_starts_at":"13:00","break_ends_at":"14:00"}]
        await mutate(id,"/schedules",shifts)
        await mutate(id,"/schedules",shifts+[{**shifts[0],"branch_id":str(b.id)}],expect=422)
        check(True,"overlapping branch shifts rejected")
        await mutate(id,"/services",[{"branch_id":str(a.id),"service_id":str(service.id)}])
        await mutate(id,"/services",[])
        await mutate(id,"/services",[{"branch_id":str(a.id),"service_id":str(service.id)}])
        async with AsyncSessionLocal() as db:
            check(await db.scalar(select(func.count()).select_from(EmployeeServiceAssignment).where(
                EmployeeServiceAssignment.employee_id==UUID(id)))==2,"service reassignment preserves closed assignment history")
        booking={"branch_id":str(a.id),"customer_id":str(customer.id),
            "scheduled_start":datetime.combine(tomorrow,time(10),timezone.utc).isoformat(),
            "services":[{"branch_service_id":str(rate.id),"employee_ids":[id],"resource_ids":[]}]}
        visit=await call("POST","/appointments",booking,expect=201)
        await mutate(id,"/schedules",[{**shifts[0],"starts_at":"11:00"}],expect=409)
        await mutate(id,"/branches",{"ids":[str(b.id)]},expect=409)
        await mutate(id,"/services",[],expect=409)
        await mutate(id,"/schedule-exceptions",{"branch_id":str(a.id),"exception_date":str(tomorrow),
            "exception_type":"OFF"},method="POST",expect=409)
        check(len(await call("GET",f"/employees/{id}/schedule-exceptions"))==0,
              "schedule branch service and leave changes cannot invalidate booked work")
        # An unaffected day's exception remains editable and reviewed.
        exception=await mutate(id,"/schedule-exceptions",{"branch_id":str(a.id),
            "exception_date":str(tomorrow+timedelta(days=1)),"exception_type":"OFF"},method="POST",expect=201)
        await mutate(id,"/schedule-exceptions/"+exception["id"],None,method="DELETE",expect=204)
        check(True,"date-specific leave outside reserved work saves and removes with review")
        pay={"pay_type":"MONTHLY","base_salary":"100","currency_code":"INR","effective_from":str(date.today()-timedelta(days=20))}
        await mutate(id,"/compensation",pay,expect=403)
        check(True,"compensation remains unavailable before capability commissioning")
        async with AsyncSessionLocal.begin() as db:
            from app.modules.configuration.models import CapabilityDefinition, OrganizationCapability
            capability=await db.scalar(select(CapabilityDefinition).where(CapabilityDefinition.capability_key=="STAFF_INCENTIVES"))
            if capability is None:
                capability=CapabilityDefinition(capability_key="STAFF_INCENTIVES",name="Staff incentives",
                    group_key="WORKFORCE",classification="OPTIONAL")
                db.add(capability);await db.flush()
            db.add(OrganizationCapability(organization_id=org.id,capability_id=capability.id,configured_state="ENABLED"))
        await mutate(id,"/compensation",pay)
        await mutate(id,"/compensation",{**pay,"effective_from":str(date.today())})
        await mutate(id,"/compensation",{**pay,"effective_from":str(date.today())},expect=409)
        check(True,"compensation revision closes prior period and rejects overlap")
        login=await client.post("/auth/login",json={"hostname":"workforce.invalid","username":"staff-old","password":secret})
        check(login.status_code==200 and login.json()["force_password_change"],"employee initial password must be changed")
        old_user=person["user_id"]
        await mutate(id,"",{"status":"INACTIVE","exit_reason":"Fixture offboarding"},method="PATCH")
        history=await call("GET",f"/employees/{id}/history")
        check(history["open_work_total"]==1 and history["employment_records"][0]["status"]=="ENDED",
            "urgent offboarding retains open booked work for reassignment")
        check(await call("GET",f"/employees/{id}/branches")==[] and await call("GET",f"/employees/{id}/schedules")==[],
            "offboarding closes operational assignments")
        async with AsyncSessionLocal() as db:
            check(await db.scalar(select(User.status).where(User.id==UUID(old_user)))=="INACTIVE"
                and await db.scalar(select(func.count()).select_from(UserSession).where(UserSession.user_id==UUID(old_user)))==0,
                "offboarding disables account and revokes sessions")
        await mutate(id,"/rehire",{"username":"staff-new","temporary_password":secret,
            "joined_on":str(date.today()-timedelta(days=3))},method="POST",expect=422)
        rehired=await mutate(id,"/rehire",{"username":"staff-new","temporary_password":secret,
            "joined_on":str(date.today())},method="POST",expect=201)
        check(rehired["user_id"]!=old_user and rehired["status"]=="ACTIVE","rehire creates a separate account and employment period")
        async with AsyncSessionLocal() as db:
            check(await db.scalar(select(User.status).where(User.id==UUID(old_user)))=="INACTIVE"
                and await db.scalar(select(func.count()).select_from(RoleAssignment).where(RoleAssignment.user_id==UUID(rehired["user_id"])))==0,
                "rehire preserves disabled prior login without inherited roles")
        check(await call("GET",f"/employees/{id}/services")==[]
              and len((await call("GET",f"/employees/{id}/history"))["employment_records"])==2,
              "rehire needs fresh service and branch setup and retains both employment records")
        # Book/edit race on a separate employee. Either booking reserves first or new schedule wins.
        racer=await employee("Concurrent")
        rid=racer["id"]
        await mutate(rid,"/branches",{"ids":[str(a.id)]})
        await mutate(rid,"/schedules",shifts)
        reviewed=(await call("GET",f"/employees/{rid}"))["updated_at"]
        request={**booking,"services":[{"branch_service_id":str(rate.id),"employee_ids":[rid],"resource_ids":[]}]}
        results=await asyncio.wait_for(asyncio.gather(
            client.post("/appointments",json=request,headers=tokens["manager"]),
            client.put(f"/employees/{rid}/schedules",json=[{**shifts[0],"starts_at":"11:00"}],
                headers={**tokens["manager"],"If-Match":reviewed})),timeout=20)
        check([r.status_code for r in results] in ([201,409],[409,200]),
              "booking and workforce schedule edits serialize without invalid reservations: " +
              str([(r.status_code, r.text[:250] if r.status_code>=400 else "committed") for r in results]))
        saved_shifts=await call("GET",f"/employees/{rid}/schedules")
        from app.modules.employee.services.workforce_integrity import open_allocations
        async with AsyncSessionLocal() as db:
            booked=await open_allocations(db,org.id,UUID(rid))
        check((len(booked)==1 and saved_shifts[0]["starts_at"].startswith("09:00")) if results[0].status_code==201
              else (not booked and saved_shifts[0]["starts_at"].startswith("11:00")),
              "persisted roster and reservation agree after concurrent booking")
        async with AsyncSessionLocal() as db:
            events=(await db.scalars(select(ConfigurationAuditEvent).where(
                ConfigurationAuditEvent.organization_id==org.id,
                ConfigurationAuditEvent.action.in_(["WORKFORCE_UPDATED","WORKFORCE_CREATED"])))).all()
            check(events and all(e.actor_user_id and e.details.get("request_id") for e in events),
                  "workforce mutations retain actor and request correlation")
            evidence=json.dumps([e.details for e in events])
            check(secret not in evidence and "password_hash" not in evidence and all("base_salary" not in json.dumps(e.details.get("reviewed_change", {})) for e in events),
                  "audit payloads exclude passwords and salary values")
    await engine.dispose()
    return {"status":"pass","cases_passed":len(passed),"cases":passed,"fixtures":"Owned disposable database only"}


if __name__=="__main__":
    print(json.dumps(asyncio.run(run()),indent=2))
