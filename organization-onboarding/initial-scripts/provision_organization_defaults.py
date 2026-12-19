"""Idempotently create missing organization-level starter configuration."""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from uuid import UUID

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.model_registry  # noqa: E402,F401
from sqlalchemy import select  # noqa: E402

from app.database import AsyncSessionLocal  # noqa: E402
from app.modules.authorization.models.permission import Permission  # noqa: E402
from app.modules.authorization.models.role import Role  # noqa: E402
from app.modules.authorization.models.role_assignment import RoleAssignment  # noqa: E402
from app.modules.authorization.models.role_permission import RolePermission  # noqa: E402
from app.modules.catalog.models.service_audience import ServiceAudience  # noqa: E402
from app.modules.configuration.models.capability_definition import CapabilityDefinition  # noqa: E402
from app.modules.configuration.models.organization_capability import OrganizationCapability  # noqa: E402
from app.modules.identity.models.user import User  # noqa: E402
from app.modules.organization.models.organization import Organization  # noqa: E402
from app.modules.organization.models.branch import Branch  # noqa: E402
from app.modules.scheduling.models.appointment_settings import AppointmentSettings  # noqa: E402

DEFAULTS_PATH = Path(__file__).resolve().parents[1] / "config" / "organization-defaults.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create missing starter data for one existing organization.")
    parser.add_argument("--organization-id", required=True, type=UUID)
    parser.add_argument("--enable-optional-capability", action="append", default=[], dest="enabled_capabilities")
    parser.add_argument("--defaults-file", type=Path, default=DEFAULTS_PATH)
    return parser.parse_args()


async def provision(organization_id: UUID, defaults: dict, enabled_capabilities: set[str]) -> None:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            organization = (await session.execute(
                select(Organization).where(Organization.id == organization_id).with_for_update()
            )).scalar_one_or_none()
            if organization is None:
                raise RuntimeError(f"Organization {organization_id} does not exist.")
            if organization.administrator_user_id is None:
                raise RuntimeError("Organization has no administrator_user_id; commission an active owner account first.")
            owner = (await session.execute(select(User).where(
                User.id == organization.administrator_user_id,
                User.organization_id == organization_id,
                User.status == "ACTIVE",
            ))).scalar_one_or_none()
            if owner is None:
                raise RuntimeError("The organization administrator is missing, inactive, or belongs to another organization.")
            branch_ids = (await session.execute(select(Branch.id).where(
                Branch.organization_id == organization_id,
                Branch.status == "ACTIVE",
            ))).scalars().all()
            if not branch_ids:
                raise RuntimeError("Create at least one active branch before organization provisioning.")

            existing_audience_codes = set((await session.execute(select(ServiceAudience.code).where(
                ServiceAudience.organization_id == organization_id,
            ))).scalars().all())
            for audience in defaults["service_audiences"]:
                if audience["code"] not in existing_audience_codes:
                    session.add(ServiceAudience(
                        organization_id=organization_id,
                        code=audience["code"],
                        name=audience["name"],
                        description=audience["description"],
                        status="ACTIVE",
                        is_system_seeded=True,
                        sort_order=audience["sort_order"],
                    ))
                    existing_audience_codes.add(audience["code"])
            await session.flush()

            permission_rows = (await session.execute(select(Permission).where(Permission.status == "ACTIVE"))).scalars().all()
            permissions_by_code = {permission.code: permission for permission in permission_rows}
            templates = defaults["role_templates"]
            security_role = (await session.execute(select(Role).where(
                Role.organization_id.is_(None), Role.code == "PLATFORM_OWNER_SECURITY",
                Role.role_type == "SYSTEM", Role.status == "ACTIVE",
            ))).scalar_one()
            security_grant = await session.scalar(select(RoleAssignment.id).where(
                RoleAssignment.role_id == security_role.id, RoleAssignment.organization_id == organization_id,
                RoleAssignment.user_id == owner.id, RoleAssignment.branch_id.is_(None),
            ).limit(1))
            if security_grant is None:
                session.add(RoleAssignment(organization_id=organization_id, user_id=owner.id, role_id=security_role.id))
            owner_security_codes = {"ROLE_VIEW", "ROLE_MANAGE", "ROLE_PERMISSION_MANAGE", "USER_PASSWORD_RESET"}
            finance_role = (await session.execute(select(Role).where(
                Role.organization_id.is_(None), Role.code == "PLATFORM_OWNER_FINANCE",
                Role.role_type == "SYSTEM", Role.status == "ACTIVE",
            ))).scalar_one()
            # Any prior assignment, including revoked, means provisioning must not restore access.
            finance_grant = await session.scalar(select(RoleAssignment.id).where(
                RoleAssignment.role_id == finance_role.id, RoleAssignment.organization_id == organization_id,
                RoleAssignment.user_id == owner.id, RoleAssignment.branch_id.is_(None),
            ).limit(1))
            if finance_grant is None:
                session.add(RoleAssignment(organization_id=organization_id, user_id=owner.id, role_id=finance_role.id))
            owner_security_codes.update({"BILLING_PRICE_OVERRIDE", "BILLING_DISCOUNT", "BILLING_TAX_OVERRIDE",
                "BILLING_DEPOSIT_CORRECT", "BILLING_REFUND", "BILLING_CLOSE", "BILLING_POLICY_MANAGE"})

            customer_role = (await session.execute(select(Role).where(
                Role.organization_id.is_(None), Role.code == "PLATFORM_OWNER_CUSTOMER",
                Role.role_type == "SYSTEM", Role.status == "ACTIVE",
            ))).scalar_one()
            customer_grant = await session.scalar(select(RoleAssignment.id).where(
                RoleAssignment.role_id == customer_role.id, RoleAssignment.organization_id == organization_id,
                RoleAssignment.user_id == owner.id, RoleAssignment.branch_id.is_(None),
            ).limit(1))
            if customer_grant is None:
                session.add(RoleAssignment(organization_id=organization_id,user_id=owner.id,role_id=customer_role.id))
            owner_security_codes.add("CUSTOMER_MERGE")
            workforce_role = (await session.execute(select(Role).where(
                Role.organization_id.is_(None), Role.code == "PLATFORM_OWNER_WORKFORCE",
                Role.role_type == "SYSTEM", Role.status == "ACTIVE",
            ))).scalar_one()
            workforce_grant = await session.scalar(select(RoleAssignment.id).where(
                RoleAssignment.role_id == workforce_role.id, RoleAssignment.organization_id == organization_id,
                RoleAssignment.user_id == owner.id, RoleAssignment.branch_id.is_(None),
            ).limit(1))
            if workforce_grant is None:
                session.add(RoleAssignment(organization_id=organization_id, user_id=owner.id, role_id=workforce_role.id))
            owner_security_codes.update({"EMPLOYEE_DOCUMENT_VIEW", "EMPLOYEE_DOCUMENT_MANAGE"})

            membership_role = (await session.execute(select(Role).where(
                Role.organization_id.is_(None), Role.code == "PLATFORM_OWNER_MEMBERSHIPS",
                Role.role_type == "SYSTEM", Role.status == "ACTIVE",
            ))).scalar_one()
            membership_grant = await session.scalar(select(RoleAssignment.id).where(
                RoleAssignment.role_id == membership_role.id, RoleAssignment.organization_id == organization_id,
                RoleAssignment.user_id == owner.id, RoleAssignment.branch_id.is_(None),
            ).limit(1))
            if membership_grant is None:
                session.add(RoleAssignment(organization_id=organization_id, user_id=owner.id, role_id=membership_role.id))
            owner_security_codes.update({"MEMBERSHIP_POLICY_VIEW", "MEMBERSHIP_POLICY_MANAGE"})

            plan_role = (await session.execute(select(Role).where(
                Role.organization_id.is_(None), Role.code == "PLATFORM_OWNER_BENEFIT_PLANS",
                Role.role_type == "SYSTEM", Role.status == "ACTIVE",
            ))).scalar_one()
            plan_grant = await session.scalar(select(RoleAssignment.id).where(
                RoleAssignment.role_id == plan_role.id, RoleAssignment.organization_id == organization_id,
                RoleAssignment.user_id == owner.id, RoleAssignment.branch_id.is_(None),
            ).limit(1))
            if plan_grant is None:
                session.add(RoleAssignment(organization_id=organization_id, user_id=owner.id, role_id=plan_role.id))
            owner_security_codes.update({"MEMBERSHIP_VIEW", "MEMBERSHIP_PLAN_MANAGE"})

            benefit_role = (await session.execute(select(Role).where(
                Role.organization_id.is_(None), Role.code == "PLATFORM_OWNER_BENEFIT_WORKFLOWS",
                Role.role_type == "SYSTEM", Role.status == "ACTIVE",
            ))).scalar_one()
            benefit_grant = await session.scalar(select(RoleAssignment.id).where(
                RoleAssignment.role_id == benefit_role.id, RoleAssignment.organization_id == organization_id,
                RoleAssignment.user_id == owner.id, RoleAssignment.branch_id.is_(None),
            ).limit(1))
            if benefit_grant is None:
                session.add(RoleAssignment(organization_id=organization_id, user_id=owner.id, role_id=benefit_role.id))
            owner_security_codes.update({"MEMBERSHIP_SELL","MEMBERSHIP_REDEEM","MEMBERSHIP_MANAGE","MEMBERSHIP_CANCEL"})

            portal_role = (await session.execute(select(Role).where(
                Role.organization_id.is_(None), Role.code == "PLATFORM_OWNER_CUSTOMER_ACCESS",
                Role.role_type == "SYSTEM", Role.status == "ACTIVE",
            ))).scalar_one()
            portal_grant = await session.scalar(select(RoleAssignment.id).where(
                RoleAssignment.role_id == portal_role.id, RoleAssignment.organization_id == organization_id,
                RoleAssignment.user_id == owner.id, RoleAssignment.branch_id.is_(None),
            ).limit(1))
            if portal_grant is None:
                session.add(RoleAssignment(organization_id=organization_id, user_id=owner.id, role_id=portal_role.id))
            owner_security_codes.update({"CUSTOMER_ACCESS_MANAGE", "CUSTOMER_ACCESS_RECOVER"})
            appointment_role = (await session.execute(select(Role).where(
                Role.organization_id.is_(None), Role.code == "PLATFORM_OWNER_APPOINTMENT_POLICY",
                Role.role_type == "SYSTEM", Role.status == "ACTIVE",
            ))).scalar_one()
            if not await session.scalar(select(RoleAssignment.id).where(
                RoleAssignment.role_id == appointment_role.id, RoleAssignment.organization_id == organization_id,
                RoleAssignment.user_id == owner.id, RoleAssignment.branch_id.is_(None),
            ).limit(1)):
                session.add(RoleAssignment(organization_id=organization_id, user_id=owner.id, role_id=appointment_role.id))
            owner_security_codes.add("APPOINTMENT_POLICY_MANAGE")


            roles_by_code: dict[str, Role] = {}
            created_roles = 0
            created_role_permissions = 0
            for template in templates:
                role = (await session.execute(select(Role).where(
                    Role.organization_id == organization_id,
                    Role.code == template["code"],
                ).with_for_update())).scalar_one_or_none()
                is_new_role = role is None
                if role is None:
                    role = Role(
                        organization_id=organization_id,
                        code=template["code"],
                        name=template["name"],
                        description=template["description"],
                        role_type=template["role_type"],
                        status="ACTIVE",
                    )
                    session.add(role)
                    await session.flush()
                    created_roles += 1
                roles_by_code[template["code"]] = role

                # Existing definitions belong to the tenant. A missing link can
                # be an intentional revocation, not an incomplete seed.
                if not is_new_role:
                    continue

                codes = permissions_by_code.keys() - owner_security_codes if template["permission_codes"] == "ALL_ACTIVE" else template["permission_codes"]
                missing_codes = sorted(set(codes) - permissions_by_code.keys())
                if missing_codes:
                    raise RuntimeError("Required permissions are missing or inactive: " + ", ".join(missing_codes) + ". Review the permission catalogue before creating this role.")
                selected = [permissions_by_code[code] for code in codes]
                existing_permission_ids = set((await session.execute(
                    select(RolePermission.permission_id).where(RolePermission.role_id == role.id)
                )).scalars().all())
                for permission in selected:
                    if permission.id not in existing_permission_ids:
                        session.add(RolePermission(role_id=role.id, permission_id=permission.id))
                        existing_permission_ids.add(permission.id)
                        created_role_permissions += 1

            admin_template = next((item for item in templates if item.get("assign_to_organization_owner")), None)
            if admin_template is not None:
                admin_role = roles_by_code[admin_template["code"]]
                prior_assignment = (await session.execute(select(RoleAssignment.id).where(
                    RoleAssignment.organization_id == organization_id,
                    RoleAssignment.user_id == owner.id,
                    RoleAssignment.role_id == admin_role.id,
                    RoleAssignment.branch_id.is_(None),
                ).limit(1))).scalar_one_or_none()
                if prior_assignment is None:
                    session.add(RoleAssignment(
                        organization_id=organization_id,
                        user_id=owner.id,
                        role_id=admin_role.id,
                        branch_id=None,
                        status="ACTIVE",
                    ))

            capability_defaults = defaults["capability_defaults"]
            capability_rows = (await session.execute(select(CapabilityDefinition).where(CapabilityDefinition.is_active.is_(True)))).scalars().all()
            configured_capability_keys = {capability.capability_key for capability in capability_rows}
            unknown_enabled = enabled_capabilities - configured_capability_keys
            if unknown_enabled:
                raise RuntimeError("Unknown or inactive capability keys requested: " + ", ".join(sorted(unknown_enabled)))
            for capability in capability_rows:
                state = "ENABLED" if capability.capability_key in enabled_capabilities else capability_defaults.get(capability.classification)
                if state not in {"ENABLED", "DISABLED"}:
                    raise RuntimeError(f"No valid default state configured for capability classification {capability.classification!r}.")
                existing = (await session.execute(select(OrganizationCapability).where(
                    OrganizationCapability.organization_id == organization_id,
                    OrganizationCapability.capability_id == capability.id,
                ).with_for_update())).scalar_one_or_none()
                if existing is None:
                    session.add(OrganizationCapability(
                        organization_id=organization_id,
                        capability_id=capability.id,
                        configured_state=state,
                    ))

            settings_row = (await session.execute(select(AppointmentSettings).where(
                AppointmentSettings.organization_id == organization_id,
                AppointmentSettings.scope_key == "ORG",
            ).with_for_update())).scalar_one_or_none()
            if settings_row is None:
                session.add(AppointmentSettings(
                    organization_id=organization_id,
                    branch_id=None,
                    scope_key="ORG",
                    settings=defaults["appointment_settings"],
                ))

        print(f"Organization defaults provisioned for {organization_id}.")
        print(f"Starter roles created: {created_roles}; role-permission links added: {created_role_permissions}.")
        print("Existing settings, capability choices, role definitions and prior assignments were preserved.")


def main() -> int:
    args = parse_args()
    try:
        defaults = json.loads(args.defaults_file.read_text(encoding="utf-8"))
        asyncio.run(provision(args.organization_id, defaults, {key.strip().upper() for key in args.enabled_capabilities if key.strip()}))
    except (OSError, json.JSONDecodeError, KeyError, ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
