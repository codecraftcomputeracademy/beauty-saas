"""Shared transaction and scope rules for access-administration mutations."""

from uuid import UUID

from sqlalchemy import select
from app.core.request_context import request_correlation

from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.modules.authorization.models.role_permission import RolePermission
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
from app.modules.organization.models.organization import Organization


async def lock_access_management(session, organization_id: UUID):
    """Serialize grant/role changes per tenant before reading authority/state."""
    organization = (await session.execute(select(Organization).where(
        Organization.id == organization_id,
    ).with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    if organization is None:
        raise ValueError("Organization not found")
    return organization


async def role_permission_codes(session, role_id: UUID, *, active_only=False) -> set[str]:
    # Include inactive definitions: a role must not carry hidden future powers
    # that the actor cannot currently delegate.
    query = select(Permission.code).join(
        RolePermission, RolePermission.permission_id == Permission.id,
    ).where(RolePermission.role_id == role_id)
    if active_only:
        query = query.where(Permission.status == "ACTIVE")
    return set((await session.scalars(query)).all())


async def has_delegation_ceiling(session, organization_id, actor_user_id, codes, branch_id=None):
    auth = AuthorizationService(session)
    manifest = await auth.get_access_manifest(organization_id, actor_user_id)
    held = set(manifest["organization_grants"])
    if branch_id is not None:
        held.update(manifest["branch_grants"].get(str(branch_id), []))
    return set(codes).issubset(held)


async def authorize_role_definition_change(session, organization_id, actor_user_id, role_id, proposed_codes=None):
    """Role definitions affect assignees throughout the tenant."""
    organization = await lock_access_management(session, organization_id)
    auth = AuthorizationService(session)
    action = "ROLE_MANAGE" if proposed_codes is None else "ROLE_PERMISSION_MANAGE"
    if not await auth.has_permission(organization_id, actor_user_id, action):
        raise ValueError("Organization-wide role administration is required")
    role = (await session.execute(select(Role).where(
        Role.id == role_id, Role.organization_id == organization_id, Role.role_type == "CUSTOM",
    ).execution_options(populate_existing=True))).scalar_one_or_none()
    if role is None or role.code.upper() == "ORGANIZATION_ADMINISTRATOR":
        raise ValueError("Protected system role cannot be changed here")
    owner_grant = (await session.execute(select(RoleAssignment.id).where(
        RoleAssignment.organization_id == organization_id,
        RoleAssignment.user_id == organization.administrator_user_id,
        RoleAssignment.role_id == role_id,
        RoleAssignment.status == "ACTIVE",
    ).limit(1))).scalar_one_or_none()
    if owner_grant is not None:
        raise ValueError("A role protecting organization owner access cannot be changed here")
    codes = await role_permission_codes(session, role_id, active_only=proposed_codes is not None)
    if proposed_codes is not None:
        codes.update(proposed_codes)
    if not await has_delegation_ceiling(session, organization_id, actor_user_id, codes):
        raise ValueError("Role permissions exceed your organization-wide permission set")
    return role


def audit_access_change(session, organization_id, actor_user_id, action, subject_id, before=None, after=None, branch_id=None):
    session.add(ConfigurationAuditEvent(
        organization_id=organization_id, actor_user_id=actor_user_id,
        branch_id=branch_id, action=action,
        scope_type="BRANCH" if branch_id else "ORGANIZATION",
        subject_key=str(subject_id), previous_values=before, new_values=after,
        details={"domain": "authorization", "request_id": request_correlation.get()},
    ))
