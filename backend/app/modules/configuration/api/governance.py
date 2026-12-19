from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.configuration.models import (
    BranchCapabilityOverride,
    CapabilityDefinition,
    CapabilityDependency,
    ConfigurationAuditEvent,
    ConfigurationChangeRequest,
    OrganizationCapability,
)
from app.modules.organization.models.branch import Branch
from app.modules.configuration.services.effective_availability_service import EffectiveAvailabilityService
from app.modules.configuration.services.change_execution_service import ApplyHandlerError

router = APIRouter(prefix="/configuration", tags=["Configuration Governance"])


class ChangeSubmitInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    change_type: str = Field(min_length=1, max_length=80)
    scope_type: str = Field(pattern="^(ORGANIZATION|BRANCH)$")
    branch_id: UUID | None = None
    subject_key: str = Field(min_length=1, max_length=120)
    proposed_values: dict[str, Any]
    reason: str | None = Field(default=None, max_length=2000)
    scheduled_for: datetime | None = None


class ChangePreviewInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    scope_type: str = Field(pattern="^(ORGANIZATION|BRANCH)$")
    branch_id: UUID | None = None
    subject_key: str = Field(min_length=1, max_length=120)
    proposed_values: dict[str, Any]


class ReviewInput(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=2000)


class CancelInput(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


def _request_out(item: ConfigurationChangeRequest) -> dict[str, Any]:
    return {
        "id": str(item.id), "organization_id": str(item.organization_id),
        "branch_id": str(item.branch_id) if item.branch_id else None,
        "scope_type": item.scope_type, "change_type": item.change_type,
        "subject_key": item.subject_key, "before_values": item.before_values,
        "proposed_values": item.proposed_values, "blockers": item.blockers,
        "warnings": item.warnings, "status": item.status,
        "requires_approval": item.requires_approval,
        "requested_by_user_id": str(item.requested_by_user_id),
        "reviewed_by_user_id": str(item.reviewed_by_user_id) if item.reviewed_by_user_id else None,
        "change_reason": item.change_reason, "review_reason": item.review_reason,
        "scheduled_for": item.scheduled_for, "reviewed_at": item.reviewed_at,
        "applied_at": item.applied_at, "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


async def _allowed(session: AsyncSession, current: CurrentUserContext, code: str, branch_id: UUID | None) -> None:
    effective_code = code
    if branch_id is not None and code == "CONFIGURATION_VIEW":
        effective_code = "BRANCH_CONFIGURATION_VIEW"
    if branch_id is not None and code == "CONFIGURATION_AUDIT_VIEW":
        effective_code = "BRANCH_CONFIGURATION_AUDIT_VIEW"
    allowed = await AuthorizationService(session).has_permission(
        organization_id=current.organization_id, user_id=current.user_id,
        permission_code=effective_code, branch_id=branch_id,
    )
    if not allowed:
        raise HTTPException(status_code=403, detail="Permission denied")


def _change_service(request: Request, session: AsyncSession):
    factory = getattr(request.app.state, "configuration_change_service_factory", None)
    if factory is None:
        raise HTTPException(status_code=503, detail="Configuration change handlers are not configured")
    return factory(session)


@router.get("/capabilities")
async def list_capabilities(
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    await _allowed(session, current, "CONFIGURATION_VIEW", None)
    rows = (await session.execute(
        select(CapabilityDefinition).where(CapabilityDefinition.is_active.is_(True))
        .order_by(CapabilityDefinition.group_key, CapabilityDefinition.sort_order, CapabilityDefinition.name)
    )).scalars().all()
    return [{"id": str(x.id), "capability_key": x.capability_key, "group_key": x.group_key,
             "name": x.name, "description": x.description, "classification": x.classification,
             "branch_override_allowed": x.branch_override_allowed} for x in rows]


@router.get("/capabilities/configuration")
async def list_capability_configuration(
    branch_id: UUID | None = None,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    """Return the complete capability state in batched queries for the settings UI."""
    await _allowed(session, current, "CONFIGURATION_VIEW", branch_id)

    if branch_id is not None:
        branch = (await session.execute(
            select(Branch.id).where(
                Branch.id == branch_id,
                Branch.organization_id == current.organization_id,
                Branch.status == "ACTIVE",
            )
        )).scalar_one_or_none()
        if branch is None:
            raise HTTPException(status_code=404, detail="Branch not found or inactive")

    stmt = (
        select(
            CapabilityDefinition,
            OrganizationCapability.configured_state.label("organization_state"),
            BranchCapabilityOverride.configured_state.label("branch_state"),
        )
        .outerjoin(
            OrganizationCapability,
            (OrganizationCapability.capability_id == CapabilityDefinition.id)
            & (OrganizationCapability.organization_id == current.organization_id),
        )
        .outerjoin(
            BranchCapabilityOverride,
            (BranchCapabilityOverride.capability_id == CapabilityDefinition.id)
            & (BranchCapabilityOverride.organization_id == current.organization_id)
            & (BranchCapabilityOverride.branch_id == branch_id),
        )
        .where(CapabilityDefinition.is_active.is_(True))
        .order_by(CapabilityDefinition.group_key, CapabilityDefinition.sort_order, CapabilityDefinition.name)
    )
    rows = (await session.execute(stmt)).all()

    dependency_rows = (await session.execute(
        select(
            CapabilityDefinition.capability_key,
            CapabilityDefinition.name,
            CapabilityDependency.depends_on_capability_id,
        )
        .join(CapabilityDependency, CapabilityDependency.capability_id == CapabilityDefinition.id)
        .where(CapabilityDefinition.is_active.is_(True))
    )).all()
    definitions_by_id = {item.id: item for item, _, _ in rows}
    dependencies_by_key: dict[str, list[dict[str, str]]] = {}
    for row in dependency_rows:
        dependency = definitions_by_id.get(row.depends_on_capability_id)
        if dependency is not None and dependency.is_active:
            dependencies_by_key.setdefault(row.capability_key, []).append({
                "capability_key": dependency.capability_key,
                "name": dependency.name,
            })

    items = []
    for capability, stored_org_state, stored_branch_state in rows:
        default_org_state = "ENABLED" if capability.classification == "CORE" else "DISABLED"
        org_state = stored_org_state or default_org_state
        branch_state = stored_branch_state if branch_id is not None else None
        effective_state = org_state if branch_state is None else ("DISABLED" if org_state != "ENABLED" else branch_state)
        if branch_id is not None and not capability.branch_override_allowed:
            branch_state = None
            effective_state = org_state
        items.append({
            "id": str(capability.id),
            "capability_key": capability.capability_key,
            "group_key": capability.group_key,
            "name": capability.name,
            "description": capability.description,
            "classification": capability.classification,
            "branch_override_allowed": capability.branch_override_allowed,
            "organization_state": org_state,
            "branch_state": branch_state or "INHERIT" if branch_id is not None else None,
            "effective_state": effective_state,
            "configuration_source": (
                "BRANCH_OVERRIDE" if branch_state is not None else
                ("ORGANIZATION" if stored_org_state is not None else "DEFAULT")
            ),
            "dependencies": dependencies_by_key.get(capability.capability_key, []),
        })
    return {"branch_id": str(branch_id) if branch_id else None, "items": items, "count": len(items)}


@router.get("/capabilities/{capability_key}/availability")
async def capability_availability(
    capability_key: str,
    branch_id: UUID | None = None,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    await _allowed(session, current, "CONFIGURATION_VIEW", branch_id)

    async def authorize(org_id: UUID, user_id: UUID, capability: str, target_branch: UUID | None) -> bool:
        # Preview the permission used by the shipped read workflow. Unreleased modules have no action.
        code = {
            "APPOINTMENTS": "APPOINTMENT_VIEW", "CLIENTS": "CUSTOMER_VIEW", "SERVICES": "SERVICE_VIEW",
            "RETAIL_PRODUCTS": "PRODUCT_VIEW", "INVENTORY_MANAGEMENT": "INVENTORY_VIEW",
            "STAFF_ROLES": "EMPLOYEE_VIEW", "STAFF_INCENTIVES": "EMPLOYEE_COMPENSATION_VIEW",
        }.get(capability)
        if code is None:
            return False
        auth = AuthorizationService(session)
        if code == "CUSTOMER_VIEW":
            return await auth.has_organization_permission(org_id, user_id, code)
        if code in {"SERVICE_VIEW", "PRODUCT_VIEW", "EMPLOYEE_VIEW", "EMPLOYEE_COMPENSATION_VIEW"}:
            return await auth.has_permission(org_id, user_id, code)
        if target_branch is None:
            return code in await auth.list_effective_permission_codes(org_id, user_id)
        return await auth.has_permission(org_id, user_id, code, target_branch)

    result = await EffectiveAvailabilityService(session, authorization_checker=authorize).resolve(
        organization_id=current.organization_id, capability_key=capability_key,
        branch_id=branch_id, user_id=current.user_id,
    )
    return {
        "capability_key": result.capability_key, "configured_state": result.configured_state,
        "configuration_source": result.configuration_source, "available": result.available,
        "reason_code": result.reason_code,
        "gates": {"entitlement": result.entitlement.__dict__,
                  "organization_configuration": result.organization_configuration.__dict__,
                  "branch_configuration": result.branch_configuration.__dict__,
                  "dependencies": result.dependencies.__dict__, "readiness": result.readiness.__dict__,
                  "authorization": result.authorization.__dict__},
    }


@router.post("/changes/preview")
async def preview_change(
    payload: ChangePreviewInput, request: Request,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    if (payload.scope_type == "BRANCH") != (payload.branch_id is not None):
        raise HTTPException(status_code=422, detail="branch_id must be supplied only for BRANCH scope")
    service = _change_service(request, session)
    permission = "CONFIGURATION_MANAGE" if payload.scope_type == "ORGANIZATION" else "BRANCH_CONFIGURATION_MANAGE"
    try:
        if not await service.permission_checker(current.organization_id, current.user_id, permission, payload.branch_id):
            raise HTTPException(status_code=403, detail="Permission denied")
        before = await service.current_values_loader(current.organization_id, payload.branch_id, payload.subject_key)
        blockers, warnings = await service.impact_analyzer(current.organization_id, payload.branch_id, payload.subject_key, payload.proposed_values)
        sensitive = await service.sensitive_change_checker(payload.subject_key, before, payload.proposed_values)
        return {"scope_type": payload.scope_type, "branch_id": str(payload.branch_id) if payload.branch_id else None,
                "subject_key": payload.subject_key, "before_values": before, "proposed_values": payload.proposed_values,
                "blockers": blockers, "warnings": warnings, "requires_approval": sensitive,
                "can_submit": not blockers}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.post("/changes", status_code=status.HTTP_201_CREATED)
async def submit_change(
    payload: ChangeSubmitInput,
    request: Request,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    if (payload.scope_type == "BRANCH") != (payload.branch_id is not None):
        raise HTTPException(status_code=422, detail="branch_id must be supplied only for BRANCH scope")
    service = _change_service(request, session)
    try:
        item = await service.submit(
            organization_id=current.organization_id, actor_user_id=current.user_id,
            change_type=payload.change_type, scope_type=payload.scope_type,
            branch_id=payload.branch_id, subject_key=payload.subject_key,
            proposed_values=payload.proposed_values, reason=payload.reason,
            scheduled_for=payload.scheduled_for,
        )
        await session.commit()
        await session.refresh(item)
        return _request_out(item)
    except PermissionError as exc:
        await session.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, LookupError) as exc:
        await session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/changes")
async def list_changes(
    status_filter: str | None = Query(default=None, alias="status", max_length=30),
    branch_id: UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    await _allowed(session, current, "CONFIGURATION_VIEW", branch_id)
    stmt = select(ConfigurationChangeRequest).where(ConfigurationChangeRequest.organization_id == current.organization_id)
    if branch_id is not None:
        stmt = stmt.where(ConfigurationChangeRequest.branch_id == branch_id)
    if status_filter:
        stmt = stmt.where(ConfigurationChangeRequest.status == status_filter.strip().upper())
    stmt = stmt.order_by(ConfigurationChangeRequest.created_at.desc()).limit(limit).offset(offset)
    rows = (await session.execute(stmt)).scalars().all()
    return {"items": [_request_out(x) for x in rows], "limit": limit, "offset": offset}


@router.get("/changes/{request_id}")
async def get_change(
    request_id: UUID,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    item = (await session.execute(select(ConfigurationChangeRequest).where(
        ConfigurationChangeRequest.id == request_id,
        ConfigurationChangeRequest.organization_id == current.organization_id,
    ))).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Configuration change request not found")
    await _allowed(session, current, "CONFIGURATION_VIEW" if item.scope_type == "ORGANIZATION" else "BRANCH_CONFIGURATION_VIEW", item.branch_id)
    return _request_out(item)


@router.post("/changes/{request_id}/review")
async def review_change(
    request_id: UUID, payload: ReviewInput, request: Request,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = _change_service(request, session)
    try:
        item = await service.review(organization_id=current.organization_id, request_id=request_id,
                                    reviewer_user_id=current.user_id, approve=payload.approve, reason=payload.reason)
        await session.commit()
        await session.refresh(item)
        return _request_out(item)
    except LookupError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        await session.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/changes/{request_id}/apply")
async def apply_change(
    request_id: UUID, request: Request,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = _change_service(request, session)
    try:
        item = await service.apply(organization_id=current.organization_id, request_id=request_id,
                                   actor_user_id=current.user_id)
        await session.commit()
        await session.refresh(item)
        return _request_out(item)
    except LookupError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        await session.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ApplyHandlerError as exc:
        # Roll back the configuration mutation first. Persist only a sanitized
        # failure code in a new transaction; never expose exception text.
        await session.rollback()
        try:
            failure_service = _change_service(request, session)
            await failure_service.record_failure(
                organization_id=current.organization_id,
                request_id=exc.request_id,
                actor_user_id=current.user_id,
                error_code="APPLY_HANDLER_ERROR",
            )
            await session.commit()
        except Exception:
            await session.rollback()
            # The original apply failure remains the response; operators should
            # monitor failure-recording errors through application logging.
        raise HTTPException(status_code=500, detail="Configuration application failed") from exc
    except RuntimeError:
        await session.rollback()
        raise HTTPException(status_code=500, detail="Configuration application failed")


@router.post("/changes/{request_id}/cancel")
async def cancel_change(
    request_id: UUID, payload: CancelInput, request: Request,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    service = _change_service(request, session)
    try:
        item = await service.cancel(organization_id=current.organization_id, request_id=request_id,
                                    actor_user_id=current.user_id, reason=payload.reason)
        await session.commit()
        await session.refresh(item)
        return _request_out(item)
    except LookupError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        await session.rollback()
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/history")
async def configuration_history(
    branch_id: UUID | None = None,
    action: str | None = Query(default=None, max_length=60),
    subject_key: str | None = Query(default=None, max_length=120),
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    await _allowed(session, current, "CONFIGURATION_AUDIT_VIEW", branch_id)
    stmt = select(ConfigurationAuditEvent).where(ConfigurationAuditEvent.organization_id == current.organization_id)
    if branch_id is not None:
        stmt = stmt.where(ConfigurationAuditEvent.branch_id == branch_id)
    if action:
        stmt = stmt.where(ConfigurationAuditEvent.action == action.strip().upper())
    if subject_key:
        stmt = stmt.where(ConfigurationAuditEvent.subject_key == subject_key.strip())
    if from_date:
        stmt = stmt.where(ConfigurationAuditEvent.created_at >= from_date)
    if to_date:
        stmt = stmt.where(ConfigurationAuditEvent.created_at <= to_date)
    rows = (await session.execute(stmt.order_by(ConfigurationAuditEvent.created_at.desc()).limit(limit).offset(offset))).scalars().all()
    return {"items": [{"id": str(x.id), "branch_id": str(x.branch_id) if x.branch_id else None,
                        "change_request_id": str(x.change_request_id) if x.change_request_id else None,
                        "actor_user_id": str(x.actor_user_id) if x.actor_user_id else None,
                        "action": x.action, "scope_type": x.scope_type, "subject_key": x.subject_key,
                        "previous_values": x.previous_values, "new_values": x.new_values,
                        "details": x.details, "reason": x.reason, "created_at": x.created_at} for x in rows],
            "limit": limit, "offset": offset}
