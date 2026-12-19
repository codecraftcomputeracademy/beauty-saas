"""Phase 1 HTTP and concurrent transaction checks in the owned rehearsal database."""
import asyncio
from datetime import date, timedelta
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
    from app.modules.authorization.models.permission import Permission
    from app.modules.authorization.models.role import Role
    from app.modules.authorization.models.role_permission import RolePermission
    from app.modules.authorization.models.role_assignment import RoleAssignment
    from app.modules.identity.models.user import User
    from app.modules.employee.models.employee import Employee
    from app.modules.employee.services.account_lifecycle import deactivate_employee_login, start_employment
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
    from app.modules.organization.models.organization import Organization
    from app.modules.identity.services.login_limits import consume, LoginRateLimit

    passed = []
    def expect(condition, name):
        if not condition:
            raise AssertionError(name)
        passed.append(name)

    hostname = "phase1-identity.invalid"
    secret, temporary, new = (token_urlsafe(18) for _ in range(3))
    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id', true)")) != marker:
            raise RuntimeError("Disposable database ownership marker mismatch")
        org = Organization(client_id=marker, slug=marker, name="Security fixture", code=marker,
                           hostname=hostname, validity_until=date.today() + timedelta(days=2))
        db.add(org)
        await db.flush()
        hashed = hash_password(secret)
        def user(name):
            return User(username=name, organization_id=org.id, password_hash=hashed)
        owner, delegate, target = map(user, ["owner", "delegate", "operator"])
        db.add_all([owner, delegate, target])
        await db.flush()
        org.administrator_user_id = owner.id
        def role(code):
            return Role(code=code, name=code, organization_id=org.id, role_type="CUSTOM")
        admin, narrow = role("TEST_DELEGATE"), role("TEST_EMPTY")
        db.add_all([admin, narrow])
        await db.flush()
        for code in ("ROLE_ASSIGN", "USER_PASSWORD_RESET"):
            perm = await db.scalar(select(Permission).where(Permission.code == code))
            if perm is None:
                perm = Permission(code=code, name=code, module="TEST")
                db.add(perm)
                await db.flush()
            db.add(RolePermission(role_id=admin.id, permission_id=perm.id))
        db.add(RoleAssignment(organization_id=org.id, user_id=delegate.id, role_id=admin.id))
        db.add(RoleAssignment(organization_id=org.id, user_id=owner.id, role_id=admin.id))
        target.principal_type = "EMPLOYEE"
        employee = Employee(organization_id=org.id, employee_code="LIFE", first_name="Fixture", user_id=target.id)
        db.add(employee)

    async def budget():
        async with AsyncSessionLocal() as db:
            try:
                await consume(db, ["test-concurrent", marker], 2)
                await db.commit()
                return True
            except LoginRateLimit:
                return False

    try:
        expect(sum(await asyncio.gather(*(budget() for _ in range(6)))) == 2, "shared budget permits exactly two concurrent requests")
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://" + hostname) as client:
            async def login(name, password=secret):
                return await client.post("/auth/login", json={"hostname": hostname, "username": name, "password": password})

            async def token(name, password=secret):
                result = await login(name, password)
                assert result.status_code == 200, "sign in " + name
                return {"Authorization": "Bearer " + result.json()["access_token"]}

            async def access(headers):
                return (await client.get("/users/me/access", headers=headers)).status_code
            from app.modules.configuration.models import CapabilityDefinition, OrganizationCapability
            from app.modules.organization.models.branch import Branch
            from app.modules.configuration.models import BranchCapabilityOverride
            from app.modules.configuration.services.workflow_availability import workflow_enabled
            async with AsyncSessionLocal.begin() as db:
                cap = await db.scalar(select(CapabilityDefinition).where(CapabilityDefinition.capability_key == "RETAIL_PRODUCTS"))
                if cap is None:
                    cap = CapabilityDefinition(capability_key="RETAIL_PRODUCTS", name="Retail", group_key="TEST",
                                               classification="OPTIONAL", branch_override_allowed=True)
                    db.add(cap)
                branch = Branch(organization_id=org.id, code="TEST", name="Fixture")
                db.add(branch)
                await db.flush()
                expect(not await workflow_enabled(db,org.id,"PRODUCT_SELL",branch.id), "uncommissioned retail is unavailable")
                db.add(OrganizationCapability(organization_id=org.id, capability_id=cap.id, configured_state="ENABLED"))
                await db.flush()
                expect(await workflow_enabled(db,org.id,"PRODUCT_SELL",branch.id), "branch inherits enabled retail")
                db.add(BranchCapabilityOverride(organization_id=org.id, branch_id=branch.id, capability_id=cap.id, configured_state="DISABLED"))
                await db.flush()
                expect(not await workflow_enabled(db,org.id,"PRODUCT_SELL",branch.id), "branch retail disable takes effect")
            actor = await token("delegate")
            old = await token("operator")
            second = await token("operator")
            expect(await access(old) == 200, "active named session usable")
            expect(await access({**old, "Host": "phase1-other.invalid"}) == 401, "token rejected on another host")
            expect((await client.post("/auth/logout", headers=second)).status_code == 204 and await access(second) == 401
                   and await access(old) == 200, "logout revokes exactly one session")
            async def reset(target_id, headers, password):
                return await client.post(f"/users/{target_id}/password-reset", headers=headers,
                    json={"actor_password": password, "temporary_password": temporary})
            expect((await reset(owner.id, actor, secret)).status_code == 403, "designated owner protected")
            expect((await reset(delegate.id, actor, secret)).status_code == 403, "self-reset uses separate workflow")
            # A peer holds the same two administrative actions at organization scope.
            async with AsyncSessionLocal.begin() as db:
                peer = User(username="peer", organization_id=org.id, password_hash=hashed)
                db.add(peer)
                await db.flush()
                db.add(RoleAssignment(organization_id=org.id, user_id=peer.id, role_id=admin.id))
            expect((await reset(peer.id, actor, secret)).status_code == 403, "equal authority reset rejected")
            expect((await reset(target.id, old, secret)).status_code == 403, "reset requires dedicated permission")
            expect((await reset(target.id, actor, "incorrect")).status_code == 403 and await access(old) == 200, "failed reauthentication retains sessions")
            expected = {"target_user_id": str(target.id), "role_id": str(narrow.id), "branch_id": None}
            outcomes = await asyncio.gather(*(client.post("/role-assignments", headers=actor, json=expected) for _ in range(2)))
            expect(sum(r.status_code == 201 for r in outcomes) == 1 and all(r.status_code in (201,400,409) for r in outcomes),
                   "concurrent duplicate grant commits once")
            expect((await reset(target.id, actor, secret)).status_code == 200 and await access(old) == 401, "reset revokes prior credentials and sessions")
            expect((await login("operator")).status_code == 401, "old password rejected")
            forced = await token("operator", temporary)
            expect(await access(forced) == 403, "temporary password restricts business access")
            result = await client.patch("/users/me/password", headers=forced, json={"current_password": temporary, "new_password": new})
            expect(result.status_code == 200 and await access(forced) == 401, "self-change revokes forced session")
            fresh = await token("operator", new)
            expect(await access(fresh) == 200, "sign-in with changed password")
            async with AsyncSessionLocal.begin() as db:
                person = await db.get(Employee, employee.id)
                await deactivate_employee_login(db, org.id, person, "End synthetic employment")
                person.status = "INACTIVE"
            expect(await access(fresh) == 401, "offboarding revokes existing session")
            async with AsyncSessionLocal.begin() as db:
                person = await db.get(Employee, employee.id)
                _, replacement = await start_employment(db, org.id, person, {}, owner.id, "rehired", temporary)
                expect(replacement.id != target.id and not await db.scalar(select(RoleAssignment.id).where(
                    RoleAssignment.user_id == replacement.id)), "rehire gets a separate account without inherited grants")
            expect(await access(fresh) == 401 and (await login("operator", new)).status_code == 401, "old employment login remains disabled")
            expect((await login("rehired", temporary)).json().get("force_password_change") is True, "rehire must change temporary password")
            async with AsyncSessionLocal.begin() as db:
                record = await db.get(User, delegate.id)
                record.status = "INACTIVE"
            async with AsyncSessionLocal.begin() as db:
                record = await db.get(User, delegate.id)
                record.status = "ACTIVE"
            expect(await access(actor) == 401, "re-enabled login does not revive a revoked session")
            async with AsyncSessionLocal() as db:
                rows = list(await db.scalars(select(ConfigurationAuditEvent).where(ConfigurationAuditEvent.organization_id == org.id)))
                expect({"ROLE_ASSIGNED","SESSION_LOGOUT","PASSWORD_RESET","PASSWORD_CHANGED"} <= {row.action for row in rows}
                       and all(row.details.get("request_id") for row in rows if row.action in {"ROLE_ASSIGNED","SESSION_LOGOUT","PASSWORD_RESET","PASSWORD_CHANGED"}),
                       "HTTP audit events have actors and request correlation")
            from scripts.recover_owner_password import recover
            owner_token = await token("owner")
            try:
                await recover(org.id, target.id, temporary)
            except ValueError:
                passed.append("operator recovery rejects account other than designated owner")
            else:
                raise AssertionError("wrong recovery target accepted")
            await recover(org.id, owner.id, temporary)
            expect(await access(owner_token) == 401 and (await login("owner", temporary)).json().get("force_password_change") is True,
                   "operator owner recovery revokes sessions and requires password change")
        return {"status":"pass", "cases_passed":len(passed), "cases":passed}
    finally:
        await engine.dispose()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
