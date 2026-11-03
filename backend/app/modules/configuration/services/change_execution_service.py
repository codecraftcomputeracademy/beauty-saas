"""Secure, transactional execution for governed configuration changes.

The caller owns the AsyncSession transaction. The supplied apply handler must
mutate configuration using this same session; never commit inside the handler.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Awaitable, Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.configuration.models import ConfigurationAuditEvent, ConfigurationChangeRequest

PermissionChecker = Callable[[UUID, UUID, str, UUID | None], Awaitable[bool]]
ImpactAnalyzer = Callable[[UUID, UUID | None, str, dict], Awaitable[tuple[list[dict], list[dict]]]]
CurrentValuesLoader = Callable[[UUID, UUID | None, str], Awaitable[dict]]
SensitiveChangeChecker = Callable[[str, dict, dict], Awaitable[bool]]
ApplyHandler = Callable[[AsyncSession, ConfigurationChangeRequest], Awaitable[None]]


class ChangeExecutionService:
    def __init__(
        self,
        session: AsyncSession,
        *,
        permission_checker: PermissionChecker,
        current_values_loader: CurrentValuesLoader,
        impact_analyzer: ImpactAnalyzer,
        sensitive_change_checker: SensitiveChangeChecker,
        apply_handler: ApplyHandler,
    ) -> None:
        self.session = session
        self.permission_checker = permission_checker
        self.current_values_loader = current_values_loader
        self.impact_analyzer = impact_analyzer
        self.sensitive_change_checker = sensitive_change_checker
        self.apply_handler = apply_handler

    async def _authorized(self, org_id: UUID, actor_id: UUID, action: str, branch_id: UUID | None) -> None:
        if not await self.permission_checker(org_id, actor_id, action, branch_id):
            raise PermissionError(f"Not authorized: {action}")

    async def _audit(self, request: ConfigurationChangeRequest, actor_id: UUID | None,
                     action: str, details: dict | None = None, reason: str | None = None) -> None:
        self.session.add(ConfigurationAuditEvent(
            organization_id=request.organization_id, branch_id=request.branch_id,
            change_request_id=request.id, actor_user_id=actor_id, action=action,
            scope_type=request.scope_type, subject_key=request.subject_key,
            previous_values=request.before_values, new_values=request.proposed_values,
            details=details or {}, reason=reason,
        ))

    async def submit(self, *, organization_id: UUID, actor_user_id: UUID,
                     change_type: str, scope_type: str, branch_id: UUID | None,
                     subject_key: str, proposed_values: dict, reason: str | None = None,
                     scheduled_for: datetime | None = None) -> ConfigurationChangeRequest:
        scope = scope_type.strip().upper()
        if scope not in {"ORGANIZATION", "BRANCH"} or ((scope == "BRANCH") != (branch_id is not None)):
            raise ValueError("Invalid configuration scope")
        if scheduled_for is not None:
            if scheduled_for.tzinfo is None or scheduled_for <= datetime.now(timezone.utc):
                raise ValueError("scheduled_for must be timezone-aware and in the future")
        permission = "CONFIGURATION_MANAGE" if scope == "ORGANIZATION" else "BRANCH_CONFIGURATION_MANAGE"
        await self._authorized(organization_id, actor_user_id, permission, branch_id)

        # Never trust a client-supplied preview/before-state. Read authoritative state now.
        before = await self.current_values_loader(organization_id, branch_id, subject_key)
        blockers, warnings = await self.impact_analyzer(organization_id, branch_id, subject_key, proposed_values)
        sensitive = await self.sensitive_change_checker(subject_key, before, proposed_values)
        status = "BLOCKED" if blockers else ("PENDING_APPROVAL" if sensitive else ("SCHEDULED" if scheduled_for else "READY_TO_APPLY"))
        request = ConfigurationChangeRequest(
            organization_id=organization_id, branch_id=branch_id, scope_type=scope,
            change_type=change_type, subject_key=subject_key, before_values=before,
            proposed_values=proposed_values, blockers=blockers, warnings=warnings,
            status=status, requires_approval=sensitive, requested_by_user_id=actor_user_id,
            change_reason=reason, scheduled_for=scheduled_for,
        )
        self.session.add(request)
        await self.session.flush()
        await self._audit(request, actor_user_id, "CHANGE_SUBMITTED", {
            "status": status, "blocker_count": len(blockers), "warning_count": len(warnings),
            "requires_approval": sensitive,
        }, reason)
        await self.session.flush()
        return request

    async def review(self, *, organization_id: UUID, request_id: UUID,
                     reviewer_user_id: UUID, approve: bool, reason: str | None = None) -> ConfigurationChangeRequest:
        request = await self._locked_request(organization_id, request_id)
        if request.status != "PENDING_APPROVAL":
            raise ValueError("Only pending approval requests can be reviewed")
        permission = "CONFIGURATION_APPROVE" if request.scope_type == "ORGANIZATION" else "BRANCH_CONFIGURATION_APPROVE"
        await self._authorized(organization_id, reviewer_user_id, permission, request.branch_id)
        if request.requested_by_user_id == reviewer_user_id:
            raise PermissionError("The requester cannot approve their own change")
        request.reviewed_by_user_id = reviewer_user_id
        request.reviewed_at = datetime.now(timezone.utc)
        request.review_reason = reason
        request.status = ("SCHEDULED" if request.scheduled_for else "READY_TO_APPLY") if approve else "REJECTED"
        await self._audit(request, reviewer_user_id, "CHANGE_APPROVED" if approve else "CHANGE_REJECTED", {"status": request.status}, reason)
        await self.session.flush()
        return request

    async def apply(self, *, organization_id: UUID, request_id: UUID,
                    actor_user_id: UUID | None = None, system_execution: bool = False) -> ConfigurationChangeRequest:
        request = await self._locked_request(organization_id, request_id)
        if request.status not in {"READY_TO_APPLY", "SCHEDULED"}:
            raise ValueError(f"Request cannot be applied from status {request.status}")
        if request.requires_approval and request.reviewed_by_user_id is None:
            raise PermissionError("Sensitive change has not been approved")
        if request.scheduled_for and request.scheduled_for > datetime.now(timezone.utc):
            raise ValueError("Scheduled change is not due yet")
        if system_execution:
            if actor_user_id is not None:
                raise ValueError("System execution must not specify a user actor")
        else:
            if actor_user_id is None:
                raise ValueError("actor_user_id is required for manual execution")
            permission = "CONFIGURATION_MANAGE" if request.scope_type == "ORGANIZATION" else "BRANCH_CONFIGURATION_MANAGE"
            await self._authorized(organization_id, actor_user_id, permission, request.branch_id)

        # Re-read both current values and blockers immediately before mutation.
        current = await self.current_values_loader(organization_id, request.branch_id, request.subject_key)
        blockers, warnings = await self.impact_analyzer(
            organization_id, request.branch_id, request.subject_key, request.proposed_values
        )
        if current != request.before_values:
            blockers = [*blockers, {"code": "CONFIGURATION_CHANGED_SINCE_SUBMISSION", "message": "Current settings differ from the submitted baseline."}]
        request.blockers, request.warnings = blockers, warnings
        if blockers:
            request.status = "BLOCKED"
            await self._audit(request, actor_user_id, "CHANGE_BLOCKED", {"blockers": blockers}, "Revalidation failed")
            await self.session.flush()
            return request

        try:
            await self.apply_handler(self.session, request)
            request.status = "APPLIED"
            request.applied_at = datetime.now(timezone.utc)
            await self._audit(request, actor_user_id, "CHANGE_APPLIED", {"system_execution": system_execution})
            await self.session.flush()
            return request
        except Exception as exc:
            # Keep failure durable: caller must commit this status in a fresh transaction
            # after rolling back the failed mutation transaction.
            raise ApplyHandlerError(request.id, str(exc)) from exc

    async def cancel(self, *, organization_id: UUID, request_id: UUID,
                     actor_user_id: UUID, reason: str | None = None) -> ConfigurationChangeRequest:
        request = await self._locked_request(organization_id, request_id)
        if request.status not in {"BLOCKED", "PENDING_APPROVAL", "SCHEDULED", "READY_TO_APPLY"}:
            raise ValueError("This request can no longer be cancelled")
        permission = "CONFIGURATION_MANAGE" if request.scope_type == "ORGANIZATION" else "BRANCH_CONFIGURATION_MANAGE"
        await self._authorized(organization_id, actor_user_id, permission, request.branch_id)
        request.status = "CANCELLED"
        await self._audit(request, actor_user_id, "CHANGE_CANCELLED", {"status": "CANCELLED"}, reason)
        await self.session.flush()
        return request

    async def record_failure(self, *, organization_id: UUID, request_id: UUID,
                             actor_user_id: UUID | None, error_code: str) -> ConfigurationChangeRequest:
        """Persist failure after the apply transaction has been rolled back.

        Call this in a fresh transaction; pass a sanitized error code, never raw
        exception text that may contain secrets or customer data.
        """
        request = await self._locked_request(organization_id, request_id)
        if request.status not in {"READY_TO_APPLY", "SCHEDULED"}:
            raise ValueError("Only an unapplied request can be marked failed")
        request.status = "FAILED"
        await self._audit(request, actor_user_id, "CHANGE_FAILED", {"error_code": error_code[:100]})
        await self.session.flush()
        return request

    async def run_due(self, *, limit: int = 50) -> list[UUID]:
        """Execute due scheduled requests; call from a worker with a transaction per batch/item."""
        if limit < 1 or limit > 500:
            raise ValueError("limit must be between 1 and 500")
        now = datetime.now(timezone.utc)
        result = await self.session.execute(
            select(ConfigurationChangeRequest)
            .where(ConfigurationChangeRequest.status == "SCHEDULED",
                   ConfigurationChangeRequest.scheduled_for <= now)
            .order_by(ConfigurationChangeRequest.scheduled_for, ConfigurationChangeRequest.created_at)
            .limit(limit).with_for_update(skip_locked=True)
        )
        ids = [row.id for row in result.scalars().all()]
        return ids

    async def _locked_request(self, organization_id: UUID, request_id: UUID) -> ConfigurationChangeRequest:
        result = await self.session.execute(
            select(ConfigurationChangeRequest).where(
                ConfigurationChangeRequest.id == request_id,
                ConfigurationChangeRequest.organization_id == organization_id,
            ).with_for_update()
        )
        request = result.scalar_one_or_none()
        if request is None:
            raise LookupError("Configuration change request not found")
        return request


class ApplyHandlerError(RuntimeError):
    def __init__(self, request_id: UUID, message: str) -> None:
        super().__init__(f"Apply handler failed for {request_id}: {message}")
        self.request_id = request_id
