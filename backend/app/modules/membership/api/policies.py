"""Policy governance is available before commissioning sales.

Current authority is always rechecked. Organization and branch writes share one
lock, so override permission cannot change between validation and persistence.
"""
import logging
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.core.request_context import request_correlation
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.authorization.branch_permissions import accessible_branch_ids
from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
from app.modules.organization.models.branch import Branch
from app.modules.membership.models import MembershipPolicyVersion
from app.modules.membership.services.policies import (
    CATALOG, INVARIANTS, POLICY_KEYS, PolicyValues, organization_values,
    next_grants, resolve_policy, lock_policies, latest_policy,
)

router = APIRouter(prefix="/memberships/policies", tags=["Membership Policy Settings"])
logger = logging.getLogger(__name__)
VIEW = "MEMBERSHIP_POLICY_VIEW"
MANAGE = "MEMBERSHIP_POLICY_MANAGE"


class PolicyWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    expected_revision: int = Field(ge=0)
    expected_organization_revision: int = Field(ge=0)
    values: dict
    overridable_keys: list[str] | None = Field(default=None, max_length=len(POLICY_KEYS))
    reason: str = Field(min_length=3, max_length=500)


async def authorize(session, current, branch_id=None, *, write=False):
    auth = AuthorizationService(session)
    codes = (MANAGE,) if write else (VIEW, MANAGE)
    allowed = False
    for code in codes:
        allowed = allowed or await auth.has_permission(current.organization_id, current.user_id, code, branch_id=branch_id)
    if not allowed:
        logger.warning("membership_policy_denied scope=%s action=%s request_id=%s", branch_id or "organization", MANAGE if write else VIEW, request_correlation.get())
        raise HTTPException(403, "Membership policy permission is required for this scope")
    if branch_id is not None:
        branch = await session.scalar(select(Branch).where(
            Branch.id == branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))
        if branch is None:
            raise HTTPException(404, "Active branch not found")


def revision(row):
    return row.revision if row else 0


def document(organization, branch=None, branch_id=None):
    values, overrides, suppressed = resolve_policy(organization, branch)
    return {
        "scope": "BRANCH" if branch_id else "ORGANIZATION",
        "branch_id": str(branch_id) if branch_id else None,
        "revision": revision(branch if branch_id else organization),
        "organization_revision": revision(organization),
        "values": values, "organization_values": organization_values(organization),
        "overrides": overrides if branch_id else {},
        "overridable_keys": sorted(organization.override_grants) if organization else [],
        "suppressed_overrides": suppressed,
        "catalog": CATALOG, "invariants": INVARIANTS,
    }


@router.get("/context")
async def policy_context(current: CurrentUserContext = Depends(get_current_user_context),
                         session: AsyncSession = Depends(get_db_session)):
    auth = AuthorizationService(session)
    can_org_view = await auth.has_permission(current.organization_id, current.user_id, VIEW)
    can_org_manage = await auth.has_permission(current.organization_id, current.user_id, MANAGE)
    ids = set(await accessible_branch_ids(session, current, VIEW)) | set(await accessible_branch_ids(session, current, MANAGE))
    if not ids and not can_org_view and not can_org_manage:
        raise HTTPException(403, "Membership policy access is required")
    branches = (await session.scalars(select(Branch).where(
        Branch.organization_id == current.organization_id, Branch.id.in_(ids), Branch.status == "ACTIVE"
    ).order_by(Branch.name, Branch.id))).all()
    return {"organization_access": can_org_view or can_org_manage, "organization_can_edit": can_org_manage,
            "branches": [{"id": str(b.id), "name": b.name, "currency_code": b.currency_code} for b in branches]}


@router.get("")
async def read_policy(branch_id: UUID | None = None,
                      current: CurrentUserContext = Depends(get_current_user_context),
                      session: AsyncSession = Depends(get_db_session)):
    await authorize(session, current, branch_id)
    await lock_policies(session, current.organization_id, shared=True)
    organization = await latest_policy(session, current.organization_id)
    branch = await latest_policy(session, current.organization_id, branch_id) if branch_id else None
    result = document(organization, branch, branch_id)
    result["can_edit"] = await AuthorizationService(session).has_permission(
        current.organization_id, current.user_id, MANAGE, branch_id=branch_id)
    return result


@router.put("")
async def save_policy(request: PolicyWrite, branch_id: UUID | None = None,
                      current: CurrentUserContext = Depends(get_current_user_context),
                      session: AsyncSession = Depends(get_db_session)):
    await authorize(session, current, branch_id, write=True)
    await lock_policies(session, current.organization_id)
    # Recheck after waiting: a branch grant/role may have changed while queued.
    await authorize(session, current, branch_id, write=True)
    organization = await latest_policy(session, current.organization_id)
    branch = await latest_policy(session, current.organization_id, branch_id) if branch_id else None
    previous = branch if branch_id else organization
    if request.expected_revision != revision(previous) or request.expected_organization_revision != revision(organization):
        raise HTTPException(409, "Policies changed since your review. Reload and review before saving.")
    if set(request.values) - POLICY_KEYS:
        raise HTTPException(422, "Unknown policy setting")
    new_revision = revision(previous) + 1
    if branch_id:
        if request.overridable_keys is not None:
            raise HTTPException(422, "Only the organization can permit branch overrides")
        allowed = organization.override_grants if organization else {}
        locked = set(request.values) - set(allowed)
        if locked:
            raise HTTPException(403, "Organization-locked settings: " + ", ".join(sorted(locked)))
        combined = {**organization_values(organization), **request.values}
        grants = {key: allowed[key] for key in request.values}
    else:
        if set(request.values) != POLICY_KEYS:
            raise HTTPException(422, "Provide every organization setting from the reviewed policy")
        if request.overridable_keys is None:
            raise HTTPException(422, "Specify which settings branches may override")
        combined = request.values
        grants = next_grants(organization.override_grants if organization else {}, request.overridable_keys, new_revision)
    try:
        normalized = PolicyValues.model_validate(combined).model_dump(mode="json")
    except ValidationError as error:
        raise HTTPException(422, "Invalid membership policy values: " + "; ".join(
            ".".join(str(part) for part in item["loc"]) + ": " + item["msg"] for item in error.errors()
        )) from error
    values = {key: normalized[key] for key in request.values}
    row = MembershipPolicyVersion(
        organization_id=current.organization_id, branch_id=branch_id,
        scope="BRANCH" if branch_id else "ORGANIZATION", scope_id=branch_id or current.organization_id,
        revision=new_revision, organization_revision=revision(organization) if branch_id else new_revision,
        values=values, override_grants=grants, actor_user_id=current.user_id, reason=request.reason,
    )
    session.add(row)
    await session.flush()
    session.add(ConfigurationAuditEvent(
        organization_id=current.organization_id, branch_id=branch_id, actor_user_id=current.user_id,
        action="MEMBERSHIP_POLICY_CHANGED", scope_type=row.scope, subject_key=str(row.id),
        previous_values={"values": previous.values, "override_grants": previous.override_grants} if previous else None,
        new_values={"values": row.values, "override_grants": row.override_grants},
        details={"domain": "memberships", "request_id": request_correlation.get(),
                 "revision": new_revision, "organization_revision": row.organization_revision},
        reason=request.reason,
    ))
    result = document(organization if branch_id else row, row if branch_id else None, branch_id)
    result["can_edit"] = True
    await session.commit()
    return result


@router.get("/history")
async def policy_history(branch_id: UUID | None = None, offset: int = Query(0, ge=0),
                         limit: int = Query(25, ge=1, le=100),
                         current: CurrentUserContext = Depends(get_current_user_context),
                         session: AsyncSession = Depends(get_db_session)):
    await authorize(session, current, branch_id)
    rows = (await session.scalars(select(MembershipPolicyVersion).where(
        MembershipPolicyVersion.organization_id == current.organization_id,
        MembershipPolicyVersion.branch_id == branch_id,
    ).order_by(MembershipPolicyVersion.revision.desc()).offset(offset).limit(limit + 1))).all()
    return {"has_more": len(rows) > limit, "items": [
        {"id": str(row.id), "revision": row.revision, "organization_revision": row.organization_revision,
         "values": row.values, "override_grants": row.override_grants, "reason": row.reason,
         "actor_user_id": str(row.actor_user_id), "created_at": row.created_at.isoformat()} for row in rows[:limit]
    ]}
