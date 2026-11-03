"""Seed the system-wide capability catalogue used by Configuration > Capabilities.

This seed is safe to run repeatedly. It creates missing definitions and refreshes
catalogue metadata for existing keys without changing organization settings,
branch overrides, or manually deactivated capability records.

Run from the backend directory:
    python -m scripts.seeds.seed_capabilities
"""
from __future__ import annotations

import asyncio

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.modules.configuration.models import CapabilityDefinition, CapabilityDependency


# The order of these groups and capabilities is reflected in the UI.
# CORE capabilities are enabled by default and cannot be disabled at organization
# level. OPTIONAL capabilities are disabled by default until enabled by an admin.
CAPABILITIES: tuple[dict, ...] = (
    # -------------------------------------------------------------------------
    # Core Operations
    # -------------------------------------------------------------------------
    {
        "capability_key": "APPOINTMENTS",
        "group_key": "Core Operations",
        "name": "Appointments",
        "description": "Manage appointments, walk-ins, staff schedules, booking rules, and appointment status tracking.",
        "classification": "CORE",
        "branch_override_allowed": False,
        "sort_order": 10,
        "dependencies": ("CLIENTS", "SERVICES"),
    },
    {
        "capability_key": "CLIENTS",
        "group_key": "Core Operations",
        "name": "Clients",
        "description": "Manage client profiles, contact information, visit history, and client relationships.",
        "classification": "CORE",
        "branch_override_allowed": False,
        "sort_order": 20,
        "dependencies": (),
    },
    {
        "capability_key": "SERVICES",
        "group_key": "Core Operations",
        "name": "Services",
        "description": "Manage service categories, service catalogue, pricing, duration, and branch availability.",
        "classification": "CORE",
        "branch_override_allowed": False,
        "sort_order": 30,
        "dependencies": (),
    },
    # -------------------------------------------------------------------------
    # Retail & Inventory
    # -------------------------------------------------------------------------
    {
        "capability_key": "RETAIL_PRODUCTS",
        "group_key": "Retail & Inventory",
        "name": "Retail Products",
        "description": "Create and manage retail products, product categories, sale prices, and product details.",
        "classification": "OPTIONAL",
        "branch_override_allowed": True,
        "sort_order": 10,
        "dependencies": (),
    },
    {
        "capability_key": "INVENTORY_MANAGEMENT",
        "group_key": "Retail & Inventory",
        "name": "Inventory Management",
        "description": "Track stock levels, stock movements, adjustments, and inventory availability by branch.",
        "classification": "OPTIONAL",
        "branch_override_allowed": True,
        "sort_order": 20,
        "dependencies": ("RETAIL_PRODUCTS",),
    },
    # -------------------------------------------------------------------------
    # Membership & Loyalty
    # -------------------------------------------------------------------------
    {
        "capability_key": "MEMBERSHIPS_PACKAGES",
        "group_key": "Membership & Loyalty",
        "name": "Memberships / Packages",
        "description": "Create and manage membership plans, prepaid packages, validity, and client entitlements.",
        "classification": "OPTIONAL",
        "branch_override_allowed": True,
        "sort_order": 10,
        "dependencies": (),
    },
    {
        "capability_key": "LOYALTY_PROGRAM",
        "group_key": "Membership & Loyalty",
        "name": "Loyalty Program",
        "description": "Reward clients with loyalty points, track balances, and manage reward rules and redemption.",
        "classification": "OPTIONAL",
        "branch_override_allowed": True,
        "sort_order": 20,
        "dependencies": ("MEMBERSHIPS_PACKAGES",),
    },
    # -------------------------------------------------------------------------
    # Staff Management
    # -------------------------------------------------------------------------
    {
        "capability_key": "STAFF_ROLES",
        "group_key": "Staff Management",
        "name": "Staff & Roles",
        "description": "Manage staff members, branch assignments, roles, access, and staff-related records.",
        "classification": "OPTIONAL",
        "branch_override_allowed": True,
        "sort_order": 10,
        "dependencies": (),
    },
    {
        "capability_key": "STAFF_INCENTIVES",
        "group_key": "Staff Management",
        "name": "Staff Incentives",
        "description": "Configure staff incentive plans and track incentive calculations and payouts.",
        "classification": "OPTIONAL",
        "branch_override_allowed": True,
        "sort_order": 20,
        "dependencies": ("STAFF_ROLES",),
    },
)


async def main() -> None:
    created_count = 0
    updated_count = 0
    dependency_created_count = 0

    async with AsyncSessionLocal() as session:
        async with session.begin():
            definitions_by_key: dict[str, CapabilityDefinition] = {}

            # Upsert definitions by their stable business key. Do not modify
            # is_active: an administrator's deliberate deactivation is retained.
            for config in CAPABILITIES:
                result = await session.execute(
                    select(CapabilityDefinition).where(
                        CapabilityDefinition.capability_key == config["capability_key"]
                    )
                )
                definition = result.scalar_one_or_none()

                metadata = {
                    "group_key": config["group_key"],
                    "name": config["name"],
                    "description": config["description"],
                    "classification": config["classification"],
                    "branch_override_allowed": config["branch_override_allowed"],
                    "sort_order": config["sort_order"],
                }

                if definition is None:
                    definition = CapabilityDefinition(
                        capability_key=config["capability_key"],
                        is_active=True,
                        **metadata,
                    )
                    session.add(definition)
                    created_count += 1
                else:
                    for field, value in metadata.items():
                        setattr(definition, field, value)
                    updated_count += 1

                definitions_by_key[config["capability_key"]] = definition

            # Flush so generated UUIDs are available for dependency records.
            await session.flush()

            existing_dependencies = set(
                (
                    capability_id,
                    depends_on_capability_id,
                )
                for capability_id, depends_on_capability_id in (
                    await session.execute(
                        select(
                            CapabilityDependency.capability_id,
                            CapabilityDependency.depends_on_capability_id,
                        )
                    )
                ).all()
            )

            for config in CAPABILITIES:
                capability = definitions_by_key[config["capability_key"]]
                for dependency_key in config["dependencies"]:
                    dependency = definitions_by_key.get(dependency_key)
                    if dependency is None:
                        raise RuntimeError(
                            f"Unknown dependency '{dependency_key}' for "
                            f"'{config['capability_key']}'."
                        )

                    pair = (capability.id, dependency.id)
                    if pair not in existing_dependencies:
                        session.add(
                            CapabilityDependency(
                                capability_id=capability.id,
                                depends_on_capability_id=dependency.id,
                            )
                        )
                        existing_dependencies.add(pair)
                        dependency_created_count += 1

    print("Capability catalogue seed completed successfully.")
    print(f"Definitions created: {created_count}")
    print(f"Definitions refreshed: {updated_count}")
    print(f"Dependencies created: {dependency_created_count}")
    print(f"Total catalogue definitions: {len(CAPABILITIES)}")
    print("Existing organization settings and branch overrides were not changed.")


if __name__ == "__main__":
    asyncio.run(main())
