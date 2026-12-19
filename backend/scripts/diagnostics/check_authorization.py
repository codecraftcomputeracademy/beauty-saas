"""Synthetic Phase 1A cases; only the container-owned rehearsal DB is allowed.

Invoke through scripts/verify_phase1_authorization.py, never against salon data.
"""

import asyncio
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys
from uuid import uuid4


def validate_environment():
    marker = os.environ.get("BEAUTY_REHEARSAL_ID", "")
    if not (
        re.fullmatch(r"[0-9a-f]{32}", marker)
        and os.environ.get("APP_ENV") == "test"
        and os.environ.get("POSTGRES_HOST") == "127.0.0.1"
        and os.environ.get("POSTGRES_DB") == "phase0_rehearsal"
        and os.environ.get("POSTGRES_USER") == "phase0"
    ):
        raise RuntimeError("Run only through the disposable Phase 1 verification command")
    return marker


async def run_cases():
    marker = validate_environment()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from sqlalchemy import select, text
    import app.model_registry  # noqa: F401
    from app.database import AsyncSessionLocal, engine
    from app.core.auth_context import CurrentUserContext
    from app.modules.authorization.api.role_assignments import get_user_effective_access
    from app.modules.authorization.models.permission import Permission
    from app.modules.authorization.models.role import Role
    from app.modules.authorization.models.role_assignment import RoleAssignment
    from app.modules.authorization.models.role_permission import RolePermission
    from app.modules.authorization.services.authorization_service import AuthorizationService, active_permission_query
    from app.modules.identity.models.user import User
    from app.modules.organization.models.branch import Branch
    from app.modules.organization.models.organization import Organization

    passed = []

    def expect(value, label):
        if not value:
            raise AssertionError(label)
        passed.append(label)

    try:
        async with AsyncSessionLocal() as session:
            try:
                ownership = await session.scalar(text("SELECT current_setting('beauty.rehearsal_id', true)"))
                if ownership != marker:
                    raise RuntimeError("Disposable database ownership marker mismatch; no fixtures written")

                def organization(suffix):
                    code = f"phase1-{marker[:8]}-{suffix}"
                    return Organization(client_id=code, name=code, slug=code, code=code, hostname=code + ".invalid", validity_until=date.today() + timedelta(days=30))

                org_a, org_b = organization("a"), organization("b")
                session.add_all([org_a, org_b])
                await session.flush()
                user_a = User(organization_id=org_a.id, username="fixture", password_hash="not-a-login-hash")
                user_b = User(organization_id=org_b.id, username="fixture", password_hash="not-a-login-hash")
                a1 = Branch(organization_id=org_a.id, code="A1", name="Fixture A1")
                a2 = Branch(organization_id=org_a.id, code="A2", name="Fixture A2")
                b1 = Branch(organization_id=org_b.id, code="B1", name="Fixture B1")
                role_a = Role(organization_id=org_a.id, code="FIXTURE_A", name="Fixture A", role_type="CUSTOM")
                role_b = Role(organization_id=org_b.id, code="FIXTURE_B", name="Fixture B", role_type="CUSTOM")
                session.add_all([user_a, user_b, a1, a2, b1, role_a, role_b])
                await session.flush()

                async def permission(code):
                    item = await session.scalar(select(Permission).where(Permission.code == code))
                    if item is None:
                        item = Permission(code=code, name=code, module="TEST")
                        session.add(item)
                        await session.flush()
                    item.status = "ACTIVE"
                    return item

                customer = await permission("CUSTOMER_VIEW")
                delegation = await permission("ROLE_ASSIGN")
                session.add_all([RolePermission(role_id=role_a.id, permission_id=customer.id), RolePermission(role_id=role_b.id, permission_id=customer.id)])
                grant = RoleAssignment(organization_id=org_a.id, user_id=user_a.id, role_id=role_a.id, branch_id=a1.id)
                session.add(grant)
                await session.flush()
                auth = AuthorizationService(session)
                current = CurrentUserContext(user_id=user_a.id, organization_id=org_a.id)

                async def decision(scope, expected, label, code="CUSTOMER_VIEW"):
                    expect(await auth.has_permission(org_a.id, user_a.id, code, scope) is expected, label)

                async def preview_codes():
                    rows = await get_user_effective_access(user_a.id, current, session)
                    return {p["code"] for row in rows for p in row["permissions"]}

                async def denied_everywhere(label):
                    await decision(a1.id, False, label + ": API denied")
                    expect((await auth.get_access_manifest(org_a.id, user_a.id))["permission_codes"] == [], label + ": empty navigation")
                    expect(await preview_codes() == set(), label + ": empty role contribution")

                await decision(a1.id, True, "assigned branch allowed")
                await decision(a2.id, False, "other branch denied")
                await decision(b1.id, False, "foreign branch denied")
                await decision(None, False, "branch grant is not organization authority")
                await decision(uuid4(), False, "unknown branch denied")
                await decision(a1.id, True, "normalized permission allowed", " customer_view ")
                await decision(a1.id, False, "unknown permission denied", "DOES_NOT_EXIST")
                expect(await auth.has_organization_permission(org_a.id, user_a.id, "CUSTOMER_VIEW"), "shared customer exception allowed")
                expect(await preview_codes() == {"CUSTOMER_VIEW"}, "active role contribution matches API")
                expect((await auth.get_access_manifest(org_a.id, user_b.id))["permission_codes"] == [], "foreign user excluded")
                expect(await get_user_effective_access(user_b.id, current, session) == [], "foreign user preview empty")

                for entity, label in [(user_a, "inactive user"), (role_a, "inactive role"), (grant, "inactive assignment"), (a1, "inactive assigned branch"), (customer, "inactive permission")]:
                    entity.status = "INACTIVE"
                    await session.flush()
                    await denied_everywhere(label)
                    entity.status = "ACTIVE"
                    await session.flush()

                now = datetime.now(timezone.utc)
                for attribute, value, label in [
                    ("valid_from", now + timedelta(days=1), "future assignment"),
                    ("valid_until", now - timedelta(days=1), "expired assignment"),
                ]:
                    setattr(grant, attribute, value)
                    await session.flush()
                    await denied_everywhere(label)
                    setattr(grant, attribute, None)
                    await session.flush()

                grant.valid_from = now
                grant.valid_until = now
                await session.flush()
                exact = active_permission_query(org_a.id, user_a.id, Permission.code, now=now)
                expect((await session.execute(exact)).scalars().all() == ["CUSTOMER_VIEW"], "validity endpoints inclusive")
                after = active_permission_query(org_a.id, user_a.id, Permission.code, now=now + timedelta(microseconds=1))
                expect((await session.execute(after)).scalars().all() == [], "after validity endpoint denied")
                grant.valid_from = grant.valid_until = None

                grant.role_id = role_b.id
                await session.flush()
                await denied_everywhere("foreign tenant role")
                grant.role_id = role_a.id
                session.add(RolePermission(role_id=role_a.id, permission_id=delegation.id))
                await session.flush()
                expect(not await auth.has_organization_permission(org_a.id, user_a.id, "ROLE_ASSIGN"), "shared customer exception cannot elevate delegation")
                manifest = await auth.get_access_manifest(org_a.id, user_a.id)
                expect(manifest["organization_grants"] == [] and manifest["branch_grants"] == {str(a1.id): ["CUSTOMER_VIEW", "ROLE_ASSIGN"]}, "manifest preserves branch authority")

                grant.branch_id = None
                await session.flush()
                await decision(None, True, "organization grant allowed")
                await decision(a2.id, True, "organization grant applies to active own branch")
                await decision(b1.id, False, "organization grant cannot cross tenants")
                a2.status = "INACTIVE"
                await session.flush()
                await decision(a2.id, False, "organization grant cannot operate at inactive branch")
                a1.status = "INACTIVE"
                await session.flush()
                await decision(None, True, "organization grant survives no active branches")
                expect((await auth.get_access_manifest(org_a.id, user_a.id))["organization_grants"] == ["CUSTOMER_VIEW", "ROLE_ASSIGN"], "manifest preserves organization authority")
                expect(await preview_codes() == {"CUSTOMER_VIEW", "ROLE_ASSIGN"}, "organization contribution matches manifest")

                role_a.organization_id = None
                role_a.role_type = "SYSTEM"
                role_a.code = "FIXTURE_SYSTEM_" + marker
                await session.flush()
                await decision(None, True, "global system role remains effective")
                # Delegation mutations use the same policies beneath every API.
                from app.modules.authorization.services.role_assignment_service import RoleAssignmentService
                from app.modules.authorization.services.administration_policy import authorize_role_definition_change
                from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
                from sqlalchemy import func
                role_a.organization_id = org_a.id
                role_a.role_type = "CUSTOM"
                role_a.code = "FIXTURE_A"
                a1.status = a2.status = "ACTIVE"
                grant.branch_id = a1.id
                target = User(organization_id=org_a.id, username="delegation-target", password_hash="not-a-login-hash")
                low = Role(organization_id=org_a.id, code="LOW", name="Low", role_type="CUSTOM")
                high = Role(organization_id=org_a.id, code="HIGH", name="High", role_type="CUSTOM")
                system = Role(organization_id=org_a.id, code="PROTECTED_SYSTEM", name="Protected system", role_type="SYSTEM")
                session.add_all([target, low, high, system])
                await session.flush()
                sensitive = await permission("USER_UPDATE")
                session.add_all([
                    RolePermission(role_id=low.id, permission_id=customer.id),
                    RolePermission(role_id=high.id, permission_id=sensitive.id),
                    RolePermission(role_id=system.id, permission_id=customer.id),
                ])
                await session.flush()
                mutations = RoleAssignmentService(session)

                async def rejected(coroutine, label):
                    try:
                        await coroutine
                    except ValueError:
                        passed.append(label)
                    else:
                        raise AssertionError(label)

                expect(not await auth.can_assign_role(org_a.id, user_a.id, target.id, high.id, a1.id), "cannot delegate unheld permission")
                expect(not await auth.can_assign_role(org_a.id, user_a.id, target.id, low.id, None), "branch delegate cannot grant org scope")
                expect(not await auth.can_assign_role(org_a.id, user_a.id, target.id, system.id, a1.id), "cannot delegate system role")
                delegated = await mutations.assign_role(org_a.id, user_a.id, target.id, low.id, a1.id)
                expect(delegated.user_id == target.id and delegated.branch_id == a1.id, "valid narrow delegation succeeds")
                await rejected(mutations.assign_role(org_a.id, user_a.id, target.id, low.id, a1.id), "duplicate delegation rejected")
                await rejected(mutations.set_assignment_status(org_a.id, delegated.id, "ACTIVE", user_b.id), "no-op mutation still checks actor")
                await rejected(mutations.update_assignment(org_a.id, user_a.id, delegated.id, high.id, a1.id), "replacement cannot elevate permissions")
                await rejected(mutations.update_assignment(org_a.id, user_a.id, delegated.id, low.id, a2.id), "replacement checks new branch")
                other_scope = RoleAssignment(organization_id=org_a.id, user_id=target.id, role_id=low.id, branch_id=a2.id)
                protected = RoleAssignment(organization_id=org_a.id, user_id=target.id, role_id=system.id, branch_id=a1.id)
                session.add_all([other_scope, protected])
                await session.flush()
                await rejected(mutations.update_assignment(org_a.id, user_a.id, other_scope.id, low.id, a1.id), "replacement checks old branch")
                await rejected(mutations.update_assignment(org_a.id, user_a.id, protected.id, low.id, a1.id), "system assignment cannot be replaced")
                await mutations.set_assignment_status(org_a.id, delegated.id, "INACTIVE", user_a.id)
                expect(delegated.status == "INACTIVE", "authorized revoke retains history")
                await mutations.set_assignment_status(org_a.id, delegated.id, "ACTIVE", user_a.id)
                expect(delegated.status == "ACTIVE", "authorized reactivation rechecks authority")
                await rejected(authorize_role_definition_change(session, org_a.id, user_a.id, low.id, {"CUSTOMER_VIEW"}), "branch delegate cannot edit tenant role definitions")
                grant.branch_id = None
                await session.flush()
                await rejected(authorize_role_definition_change(session, org_a.id, user_a.id, low.id, set()), "assignment alone cannot compose a role")
                composition = await permission("ROLE_PERMISSION_MANAGE")
                session.add(RolePermission(role_id=role_a.id, permission_id=composition.id))
                await session.flush()
                expect((await authorize_role_definition_change(session, org_a.id, user_a.id, low.id, {"CUSTOMER_VIEW"})).id == low.id, "org delegate can compose within ceiling")
                await rejected(authorize_role_definition_change(session, org_a.id, user_a.id, role_a.id, {"USER_UPDATE"}), "role composition cannot self-elevate")
                await rejected(authorize_role_definition_change(session, org_a.id, user_a.id, high.id, set()), "cannot rewrite a role beyond current authority")
                retired = await permission("FIXTURE_RETIRED")
                retired.status = "INACTIVE"
                retired_link = RolePermission(role_id=low.id, permission_id=retired.id)
                session.add(retired_link)
                await session.flush()
                expect(not await auth.can_assign_role(org_a.id, user_a.id, target.id, low.id, a1.id), "role with dormant authority cannot be delegated")
                await rejected(authorize_role_definition_change(session, org_a.id, user_a.id, low.id, {"CUSTOMER_VIEW", retired.code}), "composition cannot retain dormant authority")
                edited = await authorize_role_definition_change(session, org_a.id, user_a.id, low.id, {"CUSTOMER_VIEW"})
                expect(edited.id == low.id, "composition permits removal of dormant authority")
                await session.delete(retired_link)
                await session.flush()
                audit_count = await session.scalar(select(func.count()).select_from(ConfigurationAuditEvent).where(ConfigurationAuditEvent.organization_id == org_a.id))
                expect(audit_count == 3, "grant and status changes audited without denied writes")
                org_a.administrator_user_id = target.id
                await session.flush()
                expect(not await auth.can_assign_role(org_a.id, user_a.id, target.id, high.id, a1.id), "owner assignments protected")
                await rejected(mutations.update_assignment(org_a.id, user_a.id, delegated.id, low.id, None), "owner assignment cannot be replaced")
                await rejected(authorize_role_definition_change(session, org_a.id, user_a.id, low.id, {"CUSTOMER_VIEW"}), "owner effective role definition protected")
                return {"status": "pass", "cases_passed": len(passed), "cases": passed, "fixtures": "two tenants, three branches; rolled back"}
            finally:
                await session.rollback()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        report = asyncio.run(run_cases())
    except Exception as exc:
        report = {"status": "fail", "error_type": type(exc).__name__, "case": str(exc) if isinstance(exc, (AssertionError, RuntimeError)) else "Database verification failed"}
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["status"] == "pass" else 1)
