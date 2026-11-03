"""Preview and govern configuration changes before any configuration is mutated.

This service intentionally does not apply configuration values. The apply step
is kept separate so blockers can be revalidated atomically at execution time.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Awaitable, Callable
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.configuration.models import ConfigurationAuditEvent, ConfigurationChangeRequest


PermissionChecker = Callable[[UUID, UUID, str, UUID | None], Awaitable[bool]]
ImpactAnalyzer = Callable[[UUID, UUID | None, str, dict], Awaitable[tuple[list[dict], list[dict]]]]


@dataclass(frozen=True)
class ChangePreview:
    scope_type: str
    subject_key: str
    before_values: dict
    proposed_values: dict
    blockers: list[dict]
    warnings: list[dict]
    can_submit: bool


class ChangeGovernanceService:
    """Create previews, submit requests, and process approval decisions."""

    def __init__(
        self,
        session: AsyncSession,
        permission_checker: PermissionChecker,
        impact_analyzer: ImpactAnalyzer | None = None,
    ) -> None:
        self.session = session
        self.permission_checker = permission_checker
        self.impact_analyzer = impact_analyzer

    async def preview(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID,
        scope_type: str,
        branch_id: UUID | None,
        subject_key: str,
        before_values: dict,
        proposed_values: dict,
    ) -> ChangePreview:
        scope = scope_type.strip().upper()
        if scope not in {"ORGANIZATION", "BRANCH"}:
            raise ValueError("scope_type must be ORGANIZATION or BRANCH")
        if (scope == "ORGANIZATION" and branch_id is not None) or (scope == "BRANCH" and branch_id is None):
            raise ValueError("branch_id must match the requested scope")
        permission = "CONFIGURATION_MANAGE" if scope == "ORGANIZATION" else "BRANCH_CONFIGURATION_MANAGE"
        if not await self.permission_checker(organization_id, actor_user_id, permission, branch_id):
            raise PermissionError("Not authorized to preview this configuration change")

        blockers: list[dict] = []
        warnings: list[dict] = []
        if self.impact_analyzer is not None:
            blockers, warnings = await self.impact_analyzer(
                organization_id, branch_id, subject_key, proposed_values
            )
        return ChangePreview(
            scope_type=scope,
            subject_key=subject_key,
            before_values=before_values,
            proposed_values=proposed_values,
            blockers=blockers,
            warnings=warnings,
            can_submit=not blockers,
        )

    async def submit(
        self,
        *,
        organization_id: UUID,
        actor_user_id: UUID,
        preview: ChangePreview,
        branch_id: UUID | None,
        change_type: str,
        requires_approval: bool = False,
        scheduled_for: datetime | None = None,
        reason: str | None = None,
    ) -> ConfigurationChangeRequest:
        if scheduled_for is not None:
            if scheduled_for.tzinfo is None:
                raise ValueError("scheduled_for must be timezone-aware")
            if scheduled_for <= datetime.now(timezone.utc):
                raise ValueError("scheduled_for must be in the future")
        if preview.blockers:
            status = "BLOCKED"
        elif requires_approval:
            status = "PENDING_APPROVAL"
        elif scheduled_for is not None:
            status = "SCHEDULED"
        else:
            status = "READY_TO_APPLY"

        request = ConfigurationChangeRequest(
            organization_id=organization_id,
            branch_id=branch_id,
            scope_type=preview.scope_type,
            change_type=change_type,
            subject_key=preview.subject_key,
            before_values=preview.before_values,
            proposed_values=preview.proposed_values,
            blockers=preview.blockers,
            warnings=preview.warnings,
            status=status,
            requires_approval=requires_approval,
            requested_by_user_id=actor_user_id,
            change_reason=reason,
            scheduled_for=scheduled_for,
        )
        self.session.add(request)
        await self.session.flush()
        self.session.add(ConfigurationAuditEvent(
            organization_id=organization_id,
            branch_id=branch_id,
            change_request_id=request.id,
            actor_user_id=actor_user_id,
            action="CHANGE_SUBMITTED",
            scope_type=preview.scope_type,
            subject_key=preview.subject_key,
            previous_values=preview.before_values,
            new_values=preview.proposed_values,
            details={"status": status, "blocker_count": len(preview.blockers), "warning_count": len(preview.warnings)},
            reason=reason,
        ))
        await self.session.flush()
        return request

    async def review(
        self,
        *,
        organization_id: UUID,
        request: ConfigurationChangeRequest,
        reviewer_user_id: UUID,
        approve: bool,
        reason: str | None = None,
    ) -> ConfigurationChangeRequest:
        if request.organization_id != organization_id:
            raise ValueError("Change request does not belong to this organization")
        if request.status != "PENDING_APPROVAL":
            raise ValueError("Only requests pending approval can be reviewed")
        permission = "CONFIGURATION_APPROVE" if request.scope_type == "ORGANIZATION" else "BRANCH_CONFIGURATION_APPROVE"
        if not await self.permission_checker(organization_id, reviewer_user_id, permission, request.branch_id):
            raise PermissionError("Not authorized to review this configuration change")
        if request.requested_by_user_id == reviewer_user_id:
            raise PermissionError("The requester cannot approve their own change")

        now = datetime.now(timezone.utc)
        request.reviewed_by_user_id = reviewer_user_id
        request.reviewed_at = now
        request.review_reason = reason
        if not approve:
            request.status = "REJECTED"
            action = "CHANGE_REJECTED"
        else:
            request.status = "SCHEDULED" if request.scheduled_for else "READY_TO_APPLY"
            action = "CHANGE_APPROVED"
        self.session.add(ConfigurationAuditEvent(
            organization_id=organization_id,
            branch_id=request.branch_id,
            change_request_id=request.id,
            actor_user_id=reviewer_user_id,
            action=action,
            scope_type=request.scope_type,
            subject_key=request.subject_key,
            previous_values=request.before_values,
            new_values=request.proposed_values,
            details={"status": request.status},
            reason=reason,
        ))
        await self.session.flush()
        return request
