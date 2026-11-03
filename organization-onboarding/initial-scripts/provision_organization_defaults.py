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
            required_codes = {
                code
                for template in templates
                for code in (template.get("permission_codes") if isinstance(template.get("permission_codes"), list) else [])
            }
            missing_codes = sorted(required_codes - permissions_by_code.keys())
            if missing_codes:
                raise RuntimeError("Required permissions are missing or inactive: " + ", ".join(missing_codes) + ". Run the global permission seed first.")

            roles_by_code: dict[str, Role] = {}
            created_roles = 0
            created_role_permissions = 0
            for template in templates:
                role = (await session.execute(select(Role).where(
                    Role.organization_id == organization_id,
                    Role.code == template["code"],
                ).with_for_update())).scalar_one_or_none()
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

                codes = permissions_by_code.keys() if template["permission_codes"] == "ALL_ACTIVE" else template["permission_codes"]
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
                active_assignment = (await session.execute(select(RoleAssignment.id).where(
                    RoleAssignment.organization_id == organization_id,
                    RoleAssignment.user_id == owner.id,
                    RoleAssignment.role_id == admin_role.id,
                    RoleAssignment.branch_id.is_(None),
                    RoleAssignment.status == "ACTIVE",
                ))).scalar_one_or_none()
                if active_assignment is None:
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
        print("Existing settings, capability choices, and role-permission links were preserved.")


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
