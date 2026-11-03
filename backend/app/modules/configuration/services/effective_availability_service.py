"""Resolve capability availability without conflating its independent gates.

The service deliberately accepts entitlement and authorization decisions from
callers: those systems remain independent sources of truth and are not
reimplemented in the configuration module.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Awaitable, Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.configuration.models import (
    BranchCapabilityOverride,
    CapabilityDefinition,
    CapabilityDependency,
    OrganizationCapability,
)
from app.modules.organization.models.branch import Branch


EntitlementChecker = Callable[[UUID, str], Awaitable[bool]]
ReadinessChecker = Callable[[UUID, UUID | None, str], Awaitable[tuple[bool, str | None]]]
AuthorizationChecker = Callable[[UUID, UUID, str, UUID | None], Awaitable[bool]]


@dataclass(frozen=True)
class GateResult:
    allowed: bool
    reason: str | None = None


@dataclass(frozen=True)
class EffectiveAvailability:
    capability_key: str
    configured_state: str
    configuration_source: str
    available: bool
    reason_code: str | None
    entitlement: GateResult
    organization_configuration: GateResult
    branch_configuration: GateResult
    dependencies: GateResult
    readiness: GateResult
    authorization: GateResult


class EffectiveAvailabilityService:
    """Compute effective capability state for a tenant and optional branch."""

    def __init__(
        self,
        session: AsyncSession,
        entitlement_checker: EntitlementChecker | None = None,
        readiness_checker: ReadinessChecker | None = None,
        authorization_checker: AuthorizationChecker | None = None,
    ) -> None:
        self.session = session
        self.entitlement_checker = entitlement_checker
        self.readiness_checker = readiness_checker
        self.authorization_checker = authorization_checker

    async def resolve(
        self,
        *,
        organization_id: UUID,
        capability_key: str,
        branch_id: UUID | None = None,
        user_id: UUID | None = None,
        use_cache: bool = True,
    ) -> EffectiveAvailability:
        # `use_cache` is reserved for the next cache adapter. This first
        # implementation intentionally performs authoritative DB reads.
        del use_cache
        key = capability_key.strip().upper()
        capability_result = await self.session.execute(
            select(CapabilityDefinition).where(
                CapabilityDefinition.capability_key == key,
                CapabilityDefinition.is_active.is_(True),
            )
        )
        capability = capability_result.scalar_one_or_none()
        if capability is None:
            return self._unavailable(key, "CAPABILITY_NOT_FOUND")

        if branch_id is not None:
            branch_result = await self.session.execute(
                select(Branch.id).where(
                    Branch.id == branch_id,
                    Branch.organization_id == organization_id,
                    Branch.status == "ACTIVE",
                )
            )
            if branch_result.scalar_one_or_none() is None:
                return self._unavailable(key, "BRANCH_NOT_FOUND_OR_INACTIVE")

        org_result = await self.session.execute(
            select(OrganizationCapability).where(
                OrganizationCapability.organization_id == organization_id,
                OrganizationCapability.capability_id == capability.id,
            )
        )
        org_setting = org_result.scalar_one_or_none()
        # Core capabilities are structurally available unless explicitly
        # disabled; optional capabilities require an explicit ENABLED row.
        if org_setting is None:
            org_enabled = capability.classification == "CORE"
            org_state = "ENABLED" if org_enabled else "DISABLED"
            org_source = "DEFAULT_CORE" if org_enabled else "NOT_CONFIGURED"
        else:
            org_enabled = org_setting.configured_state == "ENABLED"
            org_state = org_setting.configured_state
            org_source = "ORGANIZATION"

        branch_state = "INHERITED"
        branch_enabled = True
        branch_source = "ORGANIZATION"
        if branch_id is not None:
            override_result = await self.session.execute(
                select(BranchCapabilityOverride).where(
                    BranchCapabilityOverride.organization_id == organization_id,
                    BranchCapabilityOverride.branch_id == branch_id,
                    BranchCapabilityOverride.capability_id == capability.id,
                )
            )
            override = override_result.scalar_one_or_none()
            if override is not None:
                if not capability.branch_override_allowed:
                    return self._unavailable(key, "BRANCH_OVERRIDE_NOT_ALLOWED")
                branch_state = override.configured_state
                branch_enabled = branch_state == "ENABLED"
                branch_source = "BRANCH_OVERRIDE"
            else:
                branch_state = "INHERITED"

        # An organization-disabled capability cannot be re-enabled by branch.
        if not org_enabled:
            branch_enabled = False

        entitlement_ok = True
        if self.entitlement_checker is not None:
            entitlement_ok = await self.entitlement_checker(organization_id, key)

        dependencies_ok, dependency_reason = await self._dependencies_satisfied(
            organization_id=organization_id,
            branch_id=branch_id,
            capability=capability,
        )

        readiness_ok, readiness_reason = True, None
        if self.readiness_checker is not None:
            readiness_ok, readiness_reason = await self.readiness_checker(
                organization_id, branch_id, key
            )

        authorization_ok = True
        if user_id is not None:
            if self.authorization_checker is None:
                authorization_ok = False
            else:
                authorization_ok = await self.authorization_checker(
                    organization_id, user_id, f"CAPABILITY_USE:{key}", branch_id
                )

        gates = {
            "ENTITLEMENT_REQUIRED": entitlement_ok,
            "ORGANIZATION_DISABLED": org_enabled,
            "BRANCH_DISABLED": branch_enabled,
            "DEPENDENCY_UNAVAILABLE": dependencies_ok,
            "NOT_READY": readiness_ok,
            "NOT_AUTHORIZED": authorization_ok,
        }
        reason = next((code for code, passed in gates.items() if not passed), None)

        return EffectiveAvailability(
            capability_key=key,
            configured_state=branch_state if branch_id is not None else org_state,
            configuration_source=branch_source if branch_id is not None else org_source,
            available=reason is None,
            reason_code=reason or dependency_reason or readiness_reason,
            entitlement=GateResult(entitlement_ok, None if entitlement_ok else "ENTITLEMENT_REQUIRED"),
            organization_configuration=GateResult(org_enabled, None if org_enabled else "ORGANIZATION_DISABLED"),
            branch_configuration=GateResult(branch_enabled, None if branch_enabled else "BRANCH_DISABLED"),
            dependencies=GateResult(dependencies_ok, dependency_reason),
            readiness=GateResult(readiness_ok, readiness_reason),
            authorization=GateResult(authorization_ok, None if authorization_ok else "NOT_AUTHORIZED"),
        )

    async def _dependencies_satisfied(
        self, *, organization_id: UUID, branch_id: UUID | None, capability: CapabilityDefinition
    ) -> tuple[bool, str | None]:
        result = await self.session.execute(
            select(CapabilityDefinition)
            .join(CapabilityDependency, CapabilityDependency.depends_on_capability_id == CapabilityDefinition.id)
            .where(CapabilityDependency.capability_id == capability.id)
        )
        dependencies = result.scalars().all()
        for dependency in dependencies:
            org_result = await self.session.execute(
                select(OrganizationCapability.configured_state).where(
                    OrganizationCapability.organization_id == organization_id,
                    OrganizationCapability.capability_id == dependency.id,
                )
            )
            state = org_result.scalar_one_or_none()
            dependency_enabled = (
                dependency.classification == "CORE" if state is None else state == "ENABLED"
            )
            if not dependency.is_active or not dependency_enabled:
                return False, f"DEPENDENCY_UNAVAILABLE:{dependency.capability_key}"
            if branch_id is not None:
                branch_result = await self.session.execute(
                    select(BranchCapabilityOverride.configured_state).where(
                        BranchCapabilityOverride.organization_id == organization_id,
                        BranchCapabilityOverride.branch_id == branch_id,
                        BranchCapabilityOverride.capability_id == dependency.id,
                    )
                )
                branch_state = branch_result.scalar_one_or_none()
                if branch_state == "DISABLED":
                    return False, f"DEPENDENCY_UNAVAILABLE:{dependency.capability_key}"
        return True, None

    @staticmethod
    def _unavailable(key: str, reason: str) -> EffectiveAvailability:
        failed = GateResult(False, reason)
        passed = GateResult(True)
        return EffectiveAvailability(
            capability_key=key, configured_state="UNKNOWN", configuration_source="NONE",
            available=False, reason_code=reason, entitlement=passed,
            organization_configuration=failed, branch_configuration=passed,
            dependencies=passed, readiness=passed, authorization=passed,
        )
