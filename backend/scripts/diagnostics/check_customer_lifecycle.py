# Actual customer lifecycle API checks; refuses databases not owned by the disposable runner.
import asyncio
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from secrets import token_urlsafe
import sys
from urllib.parse import quote
from check_authorization import validate_environment

async def run():
    marker=validate_environment()
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select, text, func
    from sqlalchemy.exc import IntegrityError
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
    from app.modules.customer.models.customer import Customer
    from app.modules.customer.models.contact_point import ContactPoint
    from app.modules.customer.models.customer_consent_event import CustomerConsentEvent
    from app.modules.customer.models.lead import Lead
    from app.modules.scheduling.models.appointment import Appointment
    from app.modules.billing.models.invoice import Invoice
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
    passed=[]
    def check(condition,label):
        if not condition: raise AssertionError(label)
        passed.append(label)
    secret=token_urlsafe(24)
    customer_codes=["CUSTOMER_VIEW","CUSTOMER_CREATE","CUSTOMER_UPDATE","CUSTOMER_RELATIONSHIP_VIEW","CUSTOMER_RELATIONSHIP_MANAGE"]
    lead_codes=["LEAD_VIEW","LEAD_CREATE","LEAD_UPDATE"]
    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id',true)"))!=marker:
            raise RuntimeError("Disposable database ownership mismatch")
        org=Organization(client_id=marker,code=marker,name="Lifecycle",slug=marker,hostname="lifecycle.invalid",validity_until=date.today()+timedelta(days=30))
        foreign=Organization(client_id=marker+"f",code=marker+"f",name="Foreign",slug=marker+"f",hostname="foreign.invalid",validity_until=date.today()+timedelta(days=30))
        db.add_all([org,foreign]); await db.flush()
        a=Branch(organization_id=org.id,code="A",name="Allowed",timezone="Asia/Kolkata",currency_code="INR")
        b=Branch(organization_id=org.id,code="B",name="Hidden",timezone="UTC",currency_code="USD")
        db.add_all([a,b]); await db.flush()
        users={}
        for name in ("owner","desk","reader","leadonly"):
            users[name]=User(organization_id=org.id,username=name,password_hash=hash_password(secret))
            db.add(users[name])
        other=Customer(organization_id=foreign.id,customer_code="FOREIGN",first_name="Foreign")
        db.add(other); await db.flush()
        org.administrator_user_id=users["owner"].id
        for code in set(customer_codes+lead_codes+["CUSTOMER_MERGE","APPOINTMENT_VIEW","BILLING_VIEW"]):
            p=await db.scalar(select(Permission).where(Permission.code==code))
            if p is None: db.add(Permission(code=code,name=code,module=code.split("_")[0]))
        await db.flush()
        perms={p.code:p.id for p in await db.scalars(select(Permission))}
        for name,codes,branch in (("owner",customer_codes+lead_codes+["CUSTOMER_MERGE","APPOINTMENT_VIEW","BILLING_VIEW"],None),
                                  ("desk",customer_codes+["APPOINTMENT_VIEW"],a.id),
                                  ("reader",["CUSTOMER_VIEW"],a.id),("leadonly",lead_codes,None)):
            role=Role(organization_id=org.id,code=name,name=name,role_type="CUSTOM")
            db.add(role); await db.flush()
            db.add_all([RolePermission(role_id=role.id,permission_id=perms[c]) for c in codes])
            db.add(RoleAssignment(organization_id=org.id,user_id=users[name].id,role_id=role.id,branch_id=branch))
        db.add_all([Customer(organization_id=org.id,customer_code=f"BULK-{i:04}",first_name="Batch",last_name=str(i)) for i in range(505)])
        db.add(Lead(organization_id=org.id,lead_code="LEGACY-ORPHAN",full_name="Legacy review",status="CONVERTED"))
    async with AsyncClient(transport=ASGITransport(app=app),base_url="http://lifecycle.invalid") as client:
        tokens={}
        for name in users:
            res=await client.post("/auth/login",json={"hostname":"lifecycle.invalid","username":name,"password":secret})
            if res.status_code!=200: raise AssertionError(f"Login {name}: {res.status_code} {res.text[:250]}")
            tokens[name]={"Authorization":"Bearer "+res.json()["access_token"]}
        async def call(method,path,body=None,actor="owner",expect=200):
            res=await client.request(method,path,json=body,headers=tokens[actor])
            if res.status_code!=expect: raise AssertionError(f"{method} {path}: expected {expect}, got {res.status_code}: {res.text[:700]}")
            return res.json()
        async def create(code,**fields):
            return await call("POST","/customers",{"customer_code":code,"first_name":code,**fields},expect=201)
        async def update(c,**fields):
            return await call("PATCH","/customers/"+c["id"],{**c,"expected_updated_at":c["updated_at"],**fields})
        async def fetch(c): return await call("GET","/customers/"+c["id"])
        async def new_lead(code,**fields):
            return await call("POST","/leads",{"lead_code":code,"full_name":"Lead Person",**fields},expect=201)
        c=await create("GUEST",first_name="Amit",last_name="Sharma",display_name="Guest 50%_",phone="+91 (98765) 43210",email="Guest@Example.com")
        for query in ("Amit Sharma","98765-43210","GUEST@example.COM","50%_"):
            result=await call("GET","/customers?include_total=true&q="+quote(query))
            check(result["total"]==1 and result["items"][0]["id"]==c["id"],"normalized customer search: "+query)
        page=await call("GET","/customers?include_total=true&offset=500&limit=25&sort=code")
        check(page["total"]==506 and len(page["items"])==6,"server pagination reaches records after 500")
        await call("GET","/customers/"+str(other.id),actor="desk",expect=404)
        await call("POST","/customers",{"customer_code":"DENIED","first_name":"Denied"},actor="reader",expect=403)
        check(True,"tenant boundary and view-only customer writes enforced")
        await call("POST","/customers",{"customer_code":"DUP","first_name":"Duplicate","phone":"0091 98765 43210"},expect=409)
        family=await create("FAMILY",phone="0091 98765 43210",allow_shared_contact=True)
        check(family["id"]!=c["id"],"shared family contact requires explicit separate-person confirmation")
        async def contender(code):
            return await client.post("/customers",headers=tokens["desk"],json={"customer_code":code,"first_name":"Race","phone":"9876500001"})
        competing=await asyncio.gather(contender("RACE1"),contender("RACE2"))
        check(sorted(r.status_code for r in competing)==[201,409],"simultaneous same-contact creation yields one customer")
        payload={**c,"expected_updated_at":c["updated_at"]}
        edits=await asyncio.gather(*[client.patch("/customers/"+c["id"],headers=tokens["desk"],json={**payload,"notes":n}) for n in ("desk one","desk two")])
        check(sorted(r.status_code for r in edits)==[200,409],"stale concurrent profile edit cannot overwrite")
        c=await fetch(c)
        await call("PATCH","/customers/"+c["id"],{**c,"expected_updated_at":None},expect=409)
        state=await call("GET","/customers/"+c["id"]+"/consents")
        check(not state["decisions"],"legacy contact has no implied consent")
        point=next(p["id"] for p in state["contacts"] if p["type"]=="PHONE")
        body={"contact_point_id":point,"purpose":"MARKETING","channel":"SMS","decision":"GRANTED","evidence":"Customer explicitly agreed at reception"}
        grant=await call("POST","/customers/"+c["id"]+"/consents",body)
        replay=await call("POST","/customers/"+c["id"]+"/consents",body)
        check(grant["id"]==replay["id"],"consent retry returns same recorded event")
        check(not (await call("GET","/customers/"+family["id"]+"/consents"))["decisions"],"shared phone does not share another person's consent")
        await call("POST","/customers/"+c["id"]+"/consents",{**body,"decision":"DENIED","evidence":"Withdrawal recorded by another desk"},expect=409)
        withdrawn=await call("POST","/customers/"+c["id"]+"/consents",{**body,"decision":"DENIED","evidence":"Customer withdrew at reception","expected_event_id":grant["id"]})
        grant=await call("POST","/customers/"+c["id"]+"/consents",{**body,"evidence":"Customer agreed again explicitly","expected_event_id":withdrawn["id"]})
        c=await update(c,phone="9876500099")
        c=await update(c,phone="+91 98765 43210",allow_shared_contact=True)
        state=await call("GET","/customers/"+c["id"]+"/consents")
        check(next(x for x in state["decisions"] if x["contact_point_id"]==point)["decision"]=="DENIED","contact removal and reuse cannot revive consent")
        await call("POST","/customers/"+c["id"]+"/consents",body,actor="reader",expect=403)
        check(True,"preference changes require customer update authority")
        lead=await new_lead("L1",phone="9876500123")
        await call("POST","/leads",{"lead_code":"FAKE","full_name":"Fake","status":"CONVERTED"},expect=422)
        await call("PATCH","/leads/"+lead["id"]+"/status",{"status":"CONVERTED","expected_updated_at":lead["updated_at"]},expect=422)
        await call("POST","/leads/"+lead["id"]+"/convert",{"customer_code":"L-C","expected_updated_at":lead["updated_at"]},actor="leadonly",expect=403)
        check(True,"ordinary status cannot fabricate conversion and lead-only user cannot create customer")
        intent={"customer_code":"L-C","expected_updated_at":lead["updated_at"]}
        results=await asyncio.gather(*[client.post("/leads/"+lead["id"]+"/convert",json=intent,headers=tokens["owner"]) for _ in range(2)])
        check(all(x.status_code==200 for x in results) and len({x.json()["customer_id"] for x in results})==1,"simultaneous identical lead conversions create one customer")
        await call("POST","/leads/"+lead["id"]+"/convert",{"existing_customer_id":c["id"]},expect=409)
        await call("PATCH","/leads/"+lead["id"]+"/status",{"status":"NEW","expected_updated_at":lead["updated_at"]},expect=409)
        check(True,"converted linkage cannot be silently replaced or reopened")
        link=await new_lead("LINK",full_name="Should not replace profile",phone="9876500456")
        await call("POST","/leads/"+link["id"]+"/convert",{"existing_customer_id":c["id"],"expected_updated_at":link["updated_at"]})
        check((await fetch(c))["first_name"]=="Amit","existing-customer conversion preserves profile")
        review=(await call("GET","/leads?q=LEGACY-ORPHAN"))[0]
        check(review["conversion_review_required"],"legacy orphan conversion remains visible for review")
        await call("POST","/leads/"+review["id"]+"/convert",{"existing_customer_id":c["id"],"expected_updated_at":review["updated_at"]})
        lost=await new_lead("LOST",status="LOST")
        await call("POST","/leads/"+lost["id"]+"/convert",{"existing_customer_id":c["id"],"expected_updated_at":lost["updated_at"]},expect=409)
        check(True,"legacy orphan can be explicitly linked; lost lead must be reopened")
        rel_type=await call("POST","/customer-relationships/types",{"code":"FAMILY","name":"Family"},expect=201)
        await call("POST","/customer-relationships",{"customer_id":c["id"],"related_customer_id":family["id"],"relationship_type_id":rel_type["id"]},expect=201)
        relationships=await call("GET","/customer-relationships?include_total=true&q=FAMILY&limit=1")
        check(relationships["total"]==1 and len(relationships["items"])==1,"relationship search and pagination include both customer names")
        await call("POST","/customer-relationships",{"customer_id":c["id"],"related_customer_id":str(other.id),"relationship_type_id":rel_type["id"]},expect=404)
        changes=await call("GET","/customers/"+c["id"]+"/history?kind=CHANGES")
        check(changes["total"]>0 and all(x["reference"].startswith("CUSTOMER_") for x in changes["items"]),"customer change history reads correlated lifecycle events")
        # Different decisions against one reviewed version cannot both commit.
        current=(await call("GET","/customers/"+c["id"]+"/consents"))["decisions"][0]
        updates=await asyncio.gather(*[client.post("/customers/"+c["id"]+"/consents",headers=tokens["owner"],
            json={**body,"expected_event_id":current["id"],"decision":decision,"evidence":"Concurrent explicit decision "+decision})
            for decision in ("GRANTED","DENIED")])
        check(sorted(r.status_code for r in updates)==[200,409],"concurrent consent decisions require fresh review")
        spare=await create("CONSENT-SOURCE",phone="9876500777")
        keep=await create("CONSENT-TARGET")
        spare_point=(await call("GET","/customers/"+spare["id"]+"/consents"))["contacts"][0]["id"]
        await call("POST","/customers/"+spare["id"]+"/consents",{**body,"contact_point_id":spare_point})
        await call("POST","/customers/"+spare["id"]+"/merge",{"target_customer_id":keep["id"],"expected_source_updated_at":spare["updated_at"],"expected_target_updated_at":keep["updated_at"],"reason":"Reviewed same person duplicate"})
        kept=await call("GET","/customers/"+keep["id"]+"/consents")
        check(len(kept["contacts"])==1 and not kept["decisions"],"copied missing contact does not inherit source consent")
        inactive=await create("INACTIVE",phone="9876500766")
        inactive=await call("PATCH","/customers/"+inactive["id"]+"/status",{"status":"INACTIVE","expected_updated_at":inactive["updated_at"]})
        inactive_point=(await call("GET","/customers/"+inactive["id"]+"/consents"))["contacts"][0]["id"]
        await call("POST","/customers/"+inactive["id"]+"/consents",{**body,"contact_point_id":inactive_point},expect=409)
        check(True,"inactive customer cannot receive a fresh consent grant")
        source=await create("ALIAS-ONLY",phone="9876500789")
        target=await create("RETAINED",phone="9876500788")
        merge={"target_customer_id":target["id"],"expected_source_updated_at":source["updated_at"],"expected_target_updated_at":target["updated_at"],"reason":"Verified duplicate of the same person"}
        await call("POST","/customers/"+source["id"]+"/merge",merge,actor="desk",expect=403)
        first=await call("POST","/customers/"+source["id"]+"/merge",merge)
        check(first==await call("POST","/customers/"+source["id"]+"/merge",merge) and (await fetch(source))["status"]=="INACTIVE","duplicate resolution retains source and is replayable")
        check((await fetch(target))["phone"]=="9876500788","merge preserves retained contact")
        by_alias=await call("GET","/customers?status=ACTIVE&q=ALIAS-ONLY")
        by_phone=await call("GET","/customers?status=ACTIVE&q=9876500789")
        check(by_alias[0]["id"]==target["id"] and by_phone[0]["id"]==target["id"],"retained customer discoverable by duplicate name and contact")
        await call("POST","/customers",{"customer_code":"ALIAS-RECREATE","first_name":"Duplicate","phone":"9876500789"},expect=409)
        await call("PATCH","/customers/"+source["id"]+"/status",{"status":"ACTIVE","expected_updated_at":(await fetch(source))["updated_at"]},expect=409)
        check(True,"alias contacts prevent accidental recreation and merged source cannot reactivate")
        async with AsyncSessionLocal.begin() as db:
            now=datetime.now(timezone.utc)
            for branch in (a,b):
                db.add(Appointment(organization_id=org.id,branch_id=branch.id,customer_id=c["id"],appointment_number="VISIT-"+branch.code,
                    scheduled_start=now,scheduled_end=now+timedelta(minutes=30),status="COMPLETED"))
                db.add(Invoice(organization_id=org.id,branch_id=branch.id,customer_id=c["id"],invoice_number="BILL-"+branch.code,
                    customer_name_snapshot="Issued original name",currency_code=branch.currency_code,subtotal=100,total_amount=100,
                    paid_amount=0,tax_amount=0,created_by_user_id=users["owner"].id))
        workspace=await call("GET","/customers/"+c["id"]+"/workspace",actor="desk")
        check(workspace["history_kinds"]==["CHANGES","VISITS"],"customer workspace hides ungranted finance and lead history")
        visits=await call("GET","/customers/"+c["id"]+"/history?kind=VISITS",actor="desk")
        check(visits["total"]==1 and visits["items"][0]["branch_id"]==str(a.id),"customer history is independently branch-scoped")
        await call("GET","/customers/"+c["id"]+"/history?kind=INVOICES",actor="desk",expect=403)
        await call("GET","/customers/"+c["id"]+"/history?kind=VISITS",actor="reader",expect=403)
        bills=await call("GET","/customers/"+c["id"]+"/history?kind=INVOICES")
        check(bills["total"]==2 and {i["currency_code"] for i in bills["items"]}=={"INR","USD"},"invoice history preserves branch currencies and exact total")
        c=await fetch(c); target=await fetch(target)
        await call("POST","/customers/"+c["id"]+"/merge",{**merge,"expected_source_updated_at":c["updated_at"],"expected_target_updated_at":target["updated_at"]},expect=409)
        check(True,"historical merge refuses to move visits or balances")
        # A visit reserving the source row must finish before duplicate resolution.
        racing=await create("MERGE-RACE")
        keep=await fetch(keep)
        ready=asyncio.Event()
        async def book_with_lock():
            async with AsyncSessionLocal.begin() as db:
                await db.scalar(select(Customer).where(Customer.id==racing["id"]).with_for_update(read=True,key_share=True))
                ready.set()
                await asyncio.sleep(0.15)
                now=datetime.now(timezone.utc)
                db.add(Appointment(organization_id=org.id,branch_id=a.id,customer_id=racing["id"],appointment_number="RACE-VISIT",
                    scheduled_start=now,scheduled_end=now+timedelta(minutes=20),status="BOOKED"))
        async def competing_merge():
            await ready.wait()
            return await client.post("/customers/"+racing["id"]+"/merge",headers=tokens["owner"],json={
                "target_customer_id":keep["id"],"expected_source_updated_at":racing["updated_at"],
                "expected_target_updated_at":keep["updated_at"],"reason":"Race fixture reviewed duplicate"})
        _,race=await asyncio.wait_for(asyncio.gather(book_with_lock(),competing_merge()),10)
        check(race.status_code==409 and not (await fetch(racing))["merged_into_customer_id"],"booking and merge serialize without orphaning a visit")
        async def rejected(statement,params,label):
            async with AsyncSessionLocal() as db:
                try:
                    await db.execute(text(statement),params); await db.commit()
                except IntegrityError:
                    await db.rollback(); check(True,label); return
                raise AssertionError(label)
        await rejected("UPDATE customer_consent_events SET decision='GRANTED' WHERE id=:id",{"id":grant["id"]},"consent records are append-only in PostgreSQL")
        await rejected("UPDATE customer_leads SET customer_id=:customer WHERE id=:id",{"customer":other.id,"id":lead["id"]},"lead linkage rejects foreign tenant at database")
        await rejected("UPDATE customer_leads SET customer_id=:customer WHERE id=:id",{"customer":source["id"],"id":lead["id"]},"alternate writers cannot reference merged customer")
        async with AsyncSessionLocal() as db:
            check(await db.scalar(select(func.count()).select_from(ContactPoint).where(ContactPoint.organization_id==org.id,ContactPoint.normalized_value=="9876500001"))==1,"concurrent contact creation stores one normalized point")
            check(await db.scalar(select(func.count()).select_from(CustomerConsentEvent).where(CustomerConsentEvent.customer_id==family["id"]))==0,"no consent copied between people")
            audit=list(await db.scalars(select(ConfigurationAuditEvent).where(ConfigurationAuditEvent.organization_id==org.id)))
            check(all(x.actor_user_id and x.details.get("request_id") for x in audit),"mutations have actor and request correlation")
            check(await db.scalar(select(func.count()).select_from(Invoice).where(Invoice.customer_name_snapshot=="Issued original name"))==2,"original invoice identity preserved")
    await engine.dispose()
    return {"status":"pass","cases_passed":len(passed),"cases":passed,"fixtures":"Synthetic tenants committed only inside owned disposable database"}

if __name__=="__main__":
    print(json.dumps(asyncio.run(run()),indent=2))
