"""Database-backed governance handlers for organization and branch capabilities.

Supported subject key: ``CAPABILITY:<CAPABILITY_KEY>``.
Proposed values: ``{"configured_state": "ENABLED|DISABLED"}`` for an
organization, and ``ENABLED|DISABLED|INHERIT`` for a branch.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import FastAPI
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.configuration.models import (
    BranchCapabilityOverride,
    CapabilityDefinition,
    CapabilityDependency,
    ConfigurationChangeRequest,
    OrganizationCapability,
)
from app.modules.configuration.services.change_execution_service import ChangeExecutionService
from app.modules.organization.models.branch import Branch

SUBJECT_PREFIX = "CAPABILITY:"
VALID_ORG_STATES = {"ENABLED", "DISABLED"}
VALID_BRANCH_STATES = {"ENABLED", "DISABLED", "INHERIT"}


def _capability_key(subject_key: str) -> str:
    value = subject_key.strip().upper()
    if not value.startswith(SUBJECT_PREFIX):
        raise ValueError("Unsupported subject_key; expected CAPABILITY:<KEY>")
    key = value[len(SUBJECT_PREFIX):]
    if not key or len(key) > 100:
        raise ValueError("Invalid capability key")
    return key


async def _get_capability(session: AsyncSession, subject_key: str) -> CapabilityDefinition:
    key = _capability_key(subject_key)
    result = await session.execute(select(CapabilityDefinition).where(
        CapabilityDefinition.capability_key == key,
        CapabilityDefinition.is_active.is_(True),
    ))
    capability = result.scalar_one_or_none()
    if capability is None:
        raise LookupError(f"Active capability not found: {key}")
    return capability


async def _org_state(session: AsyncSession, organization_id: UUID,
                     capability: CapabilityDefinition) -> str:
    result = await session.execute(select(OrganizationCapability.configured_state).where(
        OrganizationCapability.organization_id == organization_id,
        OrganizationCapability.capability_id == capability.id,
    ))
    state = result.scalar_one_or_none()
    if state is not None:
        return state
    return "ENABLED" if capability.classification == "CORE" else "DISABLED"


async def _branch_state(session: AsyncSession, organization_id: UUID, branch_id: UUID,
                        capability: CapabilityDefinition) -> str:
    result = await session.execute(select(BranchCapabilityOverride.configured_state).where(
        BranchCapabilityOverride.organization_id == organization_id,
        BranchCapabilityOverride.branch_id == branch_id,
        BranchCapabilityOverride.capability_id == capability.id,
    ))
    state = result.scalar_one_or_none()
    return state if state is not None else "INHERIT"


def _effective(org_state: str, branch_state: str | None) -> str:
    if org_state != "ENABLED":
        return "DISABLED"
    return org_state if branch_state in (None, "INHERIT") else branch_state


def build_capability_change_service(session: AsyncSession) -> ChangeExecutionService:
    async def permission_checker(org_id: UUID, user_id: UUID, code: str,
                                 branch_id: UUID | None) -> bool:
        return await AuthorizationService(session).has_permission(
            organization_id=org_id, user_id=user_id,
            permission_code=code, branch_id=branch_id,
        )

    async def current_values_loader(org_id: UUID, branch_id: UUID | None,
                                    subject_key: str) -> dict[str, Any]:
        capability = await _get_capability(session, subject_key)
        org_state = await _org_state(session, org_id, capability)
        if branch_id is None:
            return {"capability_key": capability.capability_key,
                    "configured_state": org_state, "configuration_source":
                    "ORGANIZATION" if org_state != ("ENABLED" if capability.classification == "CORE" else "DISABLED") else "DEFAULT"}
        branch_result = await session.execute(select(Branch.id).where(
            Branch.id == branch_id, Branch.organization_id == org_id,
            Branch.status == "ACTIVE",
        ))
        if branch_result.scalar_one_or_none() is None:
            raise LookupError("Branch not found or inactive in this organization")
        override = await _branch_state(session, org_id, branch_id, capability)
        return {"capability_key": capability.capability_key,
                "configured_state": override,
                "effective_state": _effective(org_state, override),
                "organization_state": org_state,
                "configuration_source": "BRANCH_OVERRIDE" if override != "INHERIT" else "ORGANIZATION"}

    async def impact_analyzer(org_id: UUID, branch_id: UUID | None,
                              subject_key: str, proposed: dict) -> tuple[list[dict], list[dict]]:
        blockers: list[dict] = []
        warnings: list[dict] = []
        capability = await _get_capability(session, subject_key)
        if set(proposed) != {"configured_state"}:
            return ([{"code": "INVALID_CAPABILITY_PAYLOAD",
                      "message": "Only configured_state may be changed for a capability."}], warnings)
        target = str(proposed.get("configured_state", "")).strip().upper()
        allowed_states = VALID_ORG_STATES if branch_id is None else VALID_BRANCH_STATES
        if target not in allowed_states:
            return ([{"code": "INVALID_CONFIGURED_STATE",
                      "message": f"Allowed values: {', '.join(sorted(allowed_states))}."}], warnings)

        org_state = await _org_state(session, org_id, capability)
        branch_override = None
        if branch_id is not None:
            branch_result = await session.execute(select(Branch.id).where(
                Branch.id == branch_id, Branch.organization_id == org_id,
                Branch.status == "ACTIVE",
            ))
            if branch_result.scalar_one_or_none() is None:
                return ([{"code": "BRANCH_NOT_FOUND_OR_INACTIVE",
                          "message": "The selected branch is not active in this organization."}], warnings)
            if not capability.branch_override_allowed:
                return ([{"code": "BRANCH_OVERRIDE_NOT_ALLOWED",
                          "message": "This capability inherits its organization setting and cannot be overridden by a branch."}], warnings)
            branch_override = await _branch_state(session, org_id, branch_id, capability)
            if target == "ENABLED" and org_state != "ENABLED":
                blockers.append({"code": "ORGANIZATION_CAPABILITY_DISABLED",
                                 "message": "A branch cannot enable a capability disabled by its organization."})

        if branch_id is None and capability.classification == "CORE" and target == "DISABLED":
            blockers.append({"code": "CORE_CAPABILITY_REQUIRED",
                             "message": "Core capabilities cannot be disabled."})

        target_effective = _effective(org_state, target if branch_id is not None else None) if branch_id is not None else target
        if target_effective == "ENABLED":
            dep_rows = (await session.execute(
                select(CapabilityDefinition).join(
                    CapabilityDependency,
                    CapabilityDependency.depends_on_capability_id == CapabilityDefinition.id,
                ).where(CapabilityDependency.capability_id == capability.id)
            )).scalars().all()
            for dependency in dep_rows:
                dep_org_state = await _org_state(session, org_id, dependency)
                dep_branch_state = None
                if branch_id is not None:
                    dep_branch_state = await _branch_state(session, org_id, branch_id, dependency)
                if not dependency.is_active or _effective(dep_org_state, dep_branch_state) != "ENABLED":
                    blockers.append({"code": "DEPENDENCY_UNAVAILABLE",
                                     "dependency": dependency.capability_key,
                                     "message": f"Enable required capability {dependency.name} first."})

        if target_effective == "DISABLED":
            dependent_rows = (await session.execute(
                select(CapabilityDefinition).join(
                    CapabilityDependency,
                    CapabilityDependency.capability_id == CapabilityDefinition.id,
                ).where(CapabilityDependency.depends_on_capability_id == capability.id,
                        CapabilityDefinition.is_active.is_(True))
            )).scalars().all()
            for dependent in dependent_rows:
                dep_org_state = await _org_state(session, org_id, dependent)
                dep_branch_state = None
                if branch_id is not None:
                    dep_branch_state = await _branch_state(session, org_id, branch_id, dependent)
                if _effective(dep_org_state, dep_branch_state) == "ENABLED":
                    blockers.append({"code": "ENABLED_DEPENDENT_CAPABILITY",
                                     "dependency": dependent.capability_key,
                                     "message": f"{dependent.name} depends on this capability and is currently enabled."})
            if branch_id is None:
                override_count = (await session.execute(select(BranchCapabilityOverride.id).where(
                    BranchCapabilityOverride.organization_id == org_id,
                    BranchCapabilityOverride.capability_id == capability.id,
                ))).scalars().all()
                if override_count:
                    warnings.append({"code": "BRANCH_OVERRIDES_WILL_BE_INEFFECTIVE",
                                     "count": len(override_count),
                                     "message": "Existing branch overrides cannot re-enable an organization-disabled capability."})
        if branch_id is not None and target == "INHERIT":
            warnings.append({"code": "BRANCH_OVERRIDE_REMOVED",
                             "message": "The branch will use the organization capability setting."})
        if not blockers and target_effective == "DISABLED":
            warnings.append({"code": "CAPABILITY_DISABLED",
                             "message": "Workflows using this capability may become unavailable."})
        return blockers, warnings

    async def sensitive_change_checker(subject_key: str, before: dict, proposed: dict) -> bool:
        # Disabling a capability is treated as sensitive; enabling/inheriting is routine.
        return str(proposed.get("configured_state", "")).upper() == "DISABLED"

    async def apply_handler(db: AsyncSession, request: ConfigurationChangeRequest) -> None:
        capability = await _get_capability(db, request.subject_key)
        state = str(request.proposed_values.get("configured_state", "")).upper()
        if request.scope_type == "ORGANIZATION":
            if state not in VALID_ORG_STATES:
                raise ValueError("Invalid organization capability state")
            result = await db.execute(select(OrganizationCapability).where(
                OrganizationCapability.organization_id == request.organization_id,
                OrganizationCapability.capability_id == capability.id,
            ).with_for_update())
            setting = result.scalar_one_or_none()
            if setting is None:
                setting = OrganizationCapability(
                    organization_id=request.organization_id,
                    capability_id=capability.id,
                    configured_state=state,
                    updated_by_user_id=request.requested_by_user_id,
                )
                db.add(setting)
            else:
                setting.configured_state = state
                setting.updated_by_user_id = request.requested_by_user_id
            return

        if request.branch_id is None:
            raise ValueError("Branch-scoped capability change requires branch_id")
        if state not in VALID_BRANCH_STATES:
            raise ValueError("Invalid branch capability state")
        if not capability.branch_override_allowed:
            raise ValueError("Branch override is not allowed for this capability")
        if state == "INHERIT":
            await db.execute(delete(BranchCapabilityOverride).where(
                BranchCapabilityOverride.organization_id == request.organization_id,
                BranchCapabilityOverride.branch_id == request.branch_id,
                BranchCapabilityOverride.capability_id == capability.id,
            ))
            return
        result = await db.execute(select(BranchCapabilityOverride).where(
            BranchCapabilityOverride.organization_id == request.organization_id,
            BranchCapabilityOverride.branch_id == request.branch_id,
            BranchCapabilityOverride.capability_id == capability.id,
        ).with_for_update())
        setting = result.scalar_one_or_none()
        if setting is None:
            setting = BranchCapabilityOverride(
                organization_id=request.organization_id, branch_id=request.branch_id,
                capability_id=capability.id, configured_state=state,
                updated_by_user_id=request.requested_by_user_id,
            )
            db.add(setting)
        else:
            setting.configured_state = state
            setting.updated_by_user_id = request.requested_by_user_id

    return ChangeExecutionService(
        session,
        permission_checker=permission_checker,
        current_values_loader=current_values_loader,
        impact_analyzer=impact_analyzer,
        sensitive_change_checker=sensitive_change_checker,
        apply_handler=apply_handler,
    )


def configure_capability_governance(app: FastAPI) -> None:
    """Register capability-specific governance callbacks for request sessions."""
    app.state.configuration_change_service_factory = build_capability_change_service
