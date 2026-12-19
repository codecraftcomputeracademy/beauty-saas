"""Actual API and concurrency checks; refuses any database not owned by the rehearsal."""
import asyncio
from datetime import date, timedelta
import json
from pathlib import Path
import sys
from secrets import token_urlsafe
from uuid import uuid4, UUID
from check_authorization import validate_environment


async def run():
    marker = validate_environment()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select, text, func
    from sqlalchemy.exc import DBAPIError
    from main import app
    from app.database import AsyncSessionLocal, engine
    from app.core.config import settings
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
    from app.modules.customer.models.customer_contact_point import CustomerContactPoint
    from app.modules.customer.models.portal_account import CustomerPortalAccount as Account, CustomerPortalChallenge as Challenge
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
    from app.modules.customer.portal import mail
    passed = []

    def check(condition, label):
        if not condition:
            raise AssertionError(label)
        passed.append(label)

    secret, customer_password, changed_password = token_urlsafe(24), token_urlsafe(24), token_urlsafe(24)
    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id', true)")) != marker:
            raise RuntimeError("Disposable database ownership mismatch")
        org = Organization(client_id=marker+"c", code=marker+"c", name="Customer access fixture", slug=marker+"c",
            hostname="customer-access.invalid", timezone="UTC", validity_until=date.today()+timedelta(days=30))
        foreign = Organization(client_id=marker+"f", code=marker+"f", name="Foreign fixture", slug=marker+"f",
            hostname="customer-foreign.invalid", timezone="UTC", validity_until=date.today()+timedelta(days=30))
        db.add_all([org, foreign]); await db.flush()
        branch = Branch(organization_id=org.id, code="A", name="Branch", country_code="IN", timezone="UTC", currency_code="INR")
        db.add(branch); await db.flush()
        permissions = {p.code:p.id for p in await db.scalars(select(Permission))}
        codes = ["CUSTOMER_VIEW", "CUSTOMER_UPDATE", "CUSTOMER_MERGE", "CUSTOMER_ACCESS_MANAGE", "CUSTOMER_ACCESS_RECOVER"]
        for code in codes:
            if code not in permissions:
                p = Permission(code=code, name=code, module="CUSTOMER", status="ACTIVE")
                db.add(p); await db.flush(); permissions[code] = p.id
        users = {}
        for name, grants, scope in (("manager", codes, None),
            ("reception", ["CUSTOMER_VIEW", "CUSTOMER_UPDATE", "CUSTOMER_ACCESS_MANAGE"], None),
            ("branch", ["CUSTOMER_VIEW", "CUSTOMER_ACCESS_MANAGE", "CUSTOMER_ACCESS_RECOVER"], branch.id)):
            u = User(organization_id=org.id, username=name, password_hash=hash_password(secret))
            role = Role(organization_id=org.id, code=name, name=name, role_type="CUSTOM")
            db.add_all([u, role]); await db.flush(); users[name] = u
            db.add_all([RolePermission(role_id=role.id, permission_id=permissions[code]) for code in grants])
            db.add(RoleAssignment(organization_id=org.id, user_id=u.id, role_id=role.id, branch_id=scope))
        first = Customer(organization_id=org.id, customer_code="C1", first_name="First", notes="PRIVATE STAFF NOTES")
        family = Customer(organization_id=org.id, customer_code="C2", first_name="Family", notes="OTHER PERSON NOTES")
        outsider = Customer(organization_id=foreign.id, customer_code="F1", first_name="Foreign")
        db.add_all([first, family, outsider]); await db.flush()
        phone = ContactPoint(organization_id=org.id, contact_type="PHONE", value="98765 43210", normalized_value="9876543210", is_verified=False)
        db.add(phone); await db.flush()
        db.add_all([CustomerContactPoint(organization_id=org.id, customer_id=c.id, contact_point_id=phone.id, is_primary=True) for c in (first, family)])

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://customer-access.invalid") as client:
        headers = {}
        for name in users:
            response = await client.post("/auth/login", json={"hostname":"customer-access.invalid", "username":name, "password":secret})
            if response.status_code != 200:
                raise AssertionError("Fixture staff login failed: " + str(response.status_code))
            headers[name] = {"Authorization": "Bearer " + response.json()["access_token"]}

        async def call(method, path, body=None, actor=None, expect=200, hostname=None):
            response = await client.request(method, ("http://"+hostname if hostname else "")+path, json=body, headers=headers.get(actor, {}))
            if response.status_code != expect:
                # Never print credential responses, proof material or submitted passwords.
                detail = response.json().get("detail") if response.headers.get("content-type", "").startswith("application/json") else None
                raise AssertionError(f"{method} {path}: expected {expect}, got {response.status_code}; detail={detail}")
            return response

        def path(c):
            return f"/customers/{c.id}/portal-account"

        async def invite(c, actor="manager"):
            access = (await call("GET", path(c), actor=actor)).json()
            return (await call("POST", path(c)+"/invitation",
                {"expected_customer_updated_at":access["customer_updated_at"], "reason":"Reviewed correct person in fixture"}, actor)).json()

        await call("GET", path(first), actor="branch", expect=403)
        await call("GET", path(outsider), actor="manager", expect=404)
        check(True, "customer account administration requires organization authority and tenant ownership")
        invitation = await invite(first, "reception")
        preview = (await call("POST", "/portal/invitation/preview",
            {k:invitation[k] for k in ("account_id","challenge_id","token")})).json()
        check(preview["display_name"]=="First" and preview["suggested_username"]=="9876543210", "proved invitation suggests own mobile without linking a shared contact")
        body = {k:invitation[k] for k in ("account_id","challenge_id","token")}
        body.update(username="9876543210", password=customer_password)
        results = await asyncio.gather(*(client.post("/portal/activate", json=body) for _ in range(2)))
        check(sorted(r.status_code for r in results)==[200,400], "concurrent invitation consumption activates exactly once")
        activation = next(r.json() for r in results if r.status_code==200)
        recovery_code = activation["recovery_code"]
        await call("POST", "/portal/activate", body, expect=400)
        check(True, "consumed invitation cannot choose credentials again")
        invitation2 = await invite(family)
        second = {k:invitation2[k] for k in ("account_id","challenge_id","token")}
        second.update(username="9876543210", password=customer_password)
        await call("POST", "/portal/activate", second, expect=409)
        second["username"]="Family.Member"
        await call("POST", "/portal/activate", second)
        check(True, "family member must choose a distinct login and retains separate customer identity")

        async def login(username, password, label):
            result = (await call("POST", "/portal/login", {"username":username,"password":password})).json()
            headers[label] = {"Authorization":"Bearer "+result["access_token"]}

        await login("98765-43210", customer_password, "first")
        await login("family.member", customer_password, "family")
        own = await call("GET", "/portal/me", actor="first")
        check(own.json()["display_name"]=="First" and "notes" not in own.json()
            and own.headers["Cache-Control"]=="no-store", "customer profile is allowlisted and never cacheable")
        check((await call("GET", "/portal/me", actor="family")).json()["display_name"]=="Family", "shared phone never exposes another family member")
        await call("GET", "/users/me/access", actor="first", expect=401)
        await call("GET", "/portal/me", actor="manager", expect=401)
        await call("GET", "/portal/me", actor="first", hostname="customer-foreign.invalid", expect=401)
        check(True, "staff customer and cross-host token substitution are rejected")
        await login("9876543210", customer_password, "first2")
        await call("POST", "/portal/logout", actor="first", expect=204)
        await call("GET", "/portal/me", actor="first", expect=401)
        await call("GET", "/portal/me", actor="first2")
        check(True, "logout revokes only the named customer session")
        async with AsyncSessionLocal.begin() as db:
            point = await db.get(ContactPoint, phone.id)
            point.value = point.normalized_value = "9876543200"
        await login("9876543210", customer_password, "first")
        await call("POST", "/portal/login", {"username":"9876543200","password":customer_password}, expect=401)
        check(True, "CRM phone changes never replace established login identity")

        await call("POST", "/portal/recovery/request", {"username":"9876543210","recovery_code":"wrong"}, expect=400)
        pending = (await call("POST", "/portal/recovery/request", {"username":"9876543210","recovery_code":recovery_code})).json()
        reset = {k:pending[k] for k in ("account_id","challenge_id","token")}
        reset["password"] = changed_password
        await call("POST", "/portal/recovery/complete", reset, expect=400)
        check(True, "saved recovery code alone cannot reset credentials")
        requests = (await call("GET", path(first)+"/recovery", actor="manager")).json()
        approval = {"expected_generation":requests["generation"],"reason":"Customer proof reviewed remotely","actor_password":secret}
        approval_path = path(first)+"/recovery/"+pending["challenge_id"]+"/approve"
        await call("POST", approval_path, approval, "reception", 403)
        await call("POST", approval_path, {**approval,"actor_password":"wrong"}, "manager", 403)
        await call("POST", approval_path, approval, "manager")
        await call("POST", approval_path, approval, "manager", 409)
        check(True, "remote approval requires dedicated authority reauthentication and pending proof")
        results = await asyncio.gather(*(client.post("/portal/recovery/complete", json=reset) for _ in range(2)))
        check(sorted(r.status_code for r in results)==[200,400], "approved recovery is consumed once under concurrency")
        new_code = next(r.json()["recovery_code"] for r in results if r.status_code==200)
        await call("GET", "/portal/me", actor="first", expect=401)
        await call("GET", "/portal/me", actor="first2", expect=401)
        await call("POST", "/portal/login", {"username":"9876543210","password":customer_password}, expect=401)
        await call("POST", "/portal/recovery/request", {"username":"9876543210","recovery_code":recovery_code}, expect=400)
        await login("9876543210", changed_password, "first")
        check(new_code != recovery_code, "recovery replaces password and saved code and revokes every old session")

        mailbox = []
        async def fake_delivery(target, purpose, account, challenge, token):
            mailbox.append((target, {"account_id":str(account.id),"challenge_id":str(challenge.id),"token":token}))
        mail.deliver = fake_delivery
        settings.customer_portal_smtp_host = "fixture.invalid"
        settings.customer_portal_smtp_sender = "fixture@example.invalid"
        await call("POST", "/portal/recovery-email", {"email":"Verified@Example.invalid","password":changed_password}, "first")
        check(mailbox[-1][0]=="verified@example.invalid", "recovery email must be explicitly chosen and proved separately from CRM")
        proof = mailbox[-1][1]
        await call("POST", "/portal/recovery-email/verify", proof, "family", 400)
        await call("POST", "/portal/recovery-email/verify", proof, "first")
        await call("GET", "/portal/me", actor="first", expect=401)
        await login("9876543210", changed_password, "first")
        check((await call("GET", "/portal/me", actor="first")).json()["recovery_email_verified"], "email verification binds one account and revokes previous sessions")
        known = (await call("POST", "/portal/recovery/email", {"username":"9876543210"})).json()
        unknown = (await call("POST", "/portal/recovery/email", {"username":"nobody"})).json()
        check(known==unknown, "email reset response does not disclose whether login exists")
        email_reset = {**mailbox[-1][1], "password":customer_password}
        await call("POST", "/portal/recovery/complete", email_reset)
        await call("POST", "/portal/recovery/complete", email_reset, expect=400)
        await login("9876543210", customer_password, "first")
        check(True, "only proved recovery email authorizes single-use email reset")

        access = (await call("GET", path(first), actor="manager")).json()
        control = {"expected_generation":access["generation"],"reason":"Reviewed in person","actor_password":secret,"identity_verified_in_person":False}
        await call("POST", path(first)+"/recovery-in-person", control, "manager", 422)
        control["identity_verified_in_person"]=True
        in_person = (await call("POST", path(first)+"/recovery-in-person", control, "manager")).json()
        await call("GET", "/portal/me", actor="first", expect=401)
        await call("POST", "/portal/recovery/complete", {**{k:in_person[k] for k in ("account_id","challenge_id","token")},"password":changed_password})
        await login("9876543210", changed_password, "first")
        check(True, "in-person recovery requires explicit verification and revokes sessions before reset")
        c = (await call("GET", f"/customers/{first.id}", actor="manager")).json()
        await call("PATCH", f"/customers/{first.id}/status", {"status":"INACTIVE","expected_updated_at":c["updated_at"]}, "manager")
        await call("GET", "/portal/me", actor="first", expect=401)
        c = (await call("GET", f"/customers/{first.id}", actor="manager")).json()
        await call("PATCH", f"/customers/{first.id}/status", {"status":"ACTIVE","expected_updated_at":c["updated_at"]}, "manager")
        await call("POST", "/portal/login", {"username":"9876543210","password":changed_password}, expect=401)
        check(True, "customer deactivation revokes access and CRM reactivation cannot revive it")
        access = (await call("GET", path(first), actor="manager")).json()
        await call("PATCH", path(first)+"/status", {"status":"ACTIVE","expected_generation":access["generation"],"reason":"Explicit review after return","actor_password":secret}, "manager")
        await call("GET", "/portal/me", actor="first", expect=401)
        await login("9876543210", changed_password, "first")
        check(True, "explicit access restoration never revives revoked sessions")
        replacement = (await call("POST", "/portal/recovery-code", {"password":changed_password}, "first")).json()
        await call("GET", "/portal/me", actor="first", expect=401)
        check(replacement["recovery_code"] != new_code, "authenticated recovery-code rotation revokes earlier sessions")
        await login("9876543210", changed_password, "first")
        await call("POST", "/portal/password", {"password":"wrong","new_password":customer_password}, "first", 401)
        await call("GET", "/portal/me", actor="first")
        await call("POST", "/portal/password", {"password":changed_password,"new_password":customer_password}, "first")
        await call("GET", "/portal/me", actor="first", expect=401)
        await login("9876543210", customer_password, "first")
        check(True, "self password change requires current password and revokes sessions only after success")

        for sql, label in [
            ("UPDATE customer_portal_accounts SET customer_id=:foreign WHERE id=:account", "database prevents reassigning customer identity"),
            ("UPDATE customer_portal_challenges SET status='APPROVED' WHERE status='CONSUMED'", "database refuses replay of consumed challenges"),
            ("DELETE FROM configuration_audit_events WHERE details->>'domain'='customer_access'", "database retains immutable customer security audit"),
        ]:
            try:
                async with AsyncSessionLocal.begin() as db:
                    await db.execute(text(sql), {"foreign":family.id,"account":UUID(invitation["account_id"])})
            except DBAPIError:
                check(True, label)
            else:
                raise AssertionError(label)
        async with AsyncSessionLocal() as db:
            events = list(await db.scalars(select(ConfigurationAuditEvent).where(ConfigurationAuditEvent.organization_id==org.id,
                ConfigurationAuditEvent.details["domain"].astext=="customer_access")))
            encoded = json.dumps([{"action":x.action,"details":x.details,"reason":x.reason} for x in events])
            check(all(x.details.get("request_id") for x in events), "customer security events retain request correlation")
            check(all(s not in encoded for s in (secret,customer_password,changed_password,recovery_code,new_code,invitation["token"])),
                "security audits contain no credentials invitations or recovery codes")
            check(await db.scalar(select(func.count()).select_from(Account).where(Account.organization_id==org.id))==2,
                "two explicit identities remain linked to their original customers")
        settings.customer_portal_enabled = False
        await call("GET", "/portal/context", expect=503)
        check(True, "deployment gate keeps unfinished customer access closed")
    await engine.dispose()
    return {"status":"pass","cases_passed":len(passed),"cases":passed,
        "fixtures":"Owned disposable database only; synthetic mail adapter; booking and receipt workflows not claimed"}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
