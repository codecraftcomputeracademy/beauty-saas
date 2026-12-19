from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.modules.authorization.models.role_permission import RolePermission
from app.modules.identity.models.user import User
from app.modules.organization.models.branch import Branch


PROTECTED_ROLE_CODE = "ORGANIZATION_ADMINISTRATOR"
SHARED_CUSTOMER_PERMISSIONS = frozenset({
    "CUSTOMER_VIEW", "CUSTOMER_CREATE", "CUSTOMER_UPDATE", "CUSTOMER_DELETE",
    "CUSTOMER_RELATIONSHIP_VIEW", "CUSTOMER_RELATIONSHIP_MANAGE",
})


def grants_shared_customer_scope(
    organization_wide: bool, active_branch_ids: set[UUID], granted_branch_ids: set[UUID],
) -> bool:
    """Compatibility helper for the tenant-shared customer master only."""
    return organization_wide or bool(active_branch_ids.intersection(granted_branch_ids))


def active_assignment_query(organization_id: UUID, user_id: UUID, *columns, now=None):
    """Common principal, role, validity and branch rules for every grant reader.

    Authentication validates organization status/expiry before authorization.
    Validity bounds are inclusive, preserving the existing permission contract.
    Permission joins are added by callers so empty roles can appear in previews.
    """
    now = now if now is not None else datetime.now(timezone.utc)
    return (
        select(*columns).select_from(User)
        .join(RoleAssignment, RoleAssignment.user_id == User.id)
        .join(Role, Role.id == RoleAssignment.role_id)
        .outerjoin(Branch, and_(
            Branch.id == RoleAssignment.branch_id,
            Branch.organization_id == organization_id,
        ))
        .where(
            User.id == user_id,
            User.organization_id == organization_id,
            User.status == "ACTIVE",
            RoleAssignment.organization_id == organization_id,
            RoleAssignment.status == "ACTIVE",
            or_(RoleAssignment.valid_from.is_(None), RoleAssignment.valid_from <= now),
            or_(RoleAssignment.valid_until.is_(None), RoleAssignment.valid_until >= now),
            Role.status == "ACTIVE",
            or_(Role.organization_id.is_(None), Role.organization_id == organization_id),
            or_(RoleAssignment.branch_id.is_(None), Branch.status == "ACTIVE"),
        )
    )


def active_permission_query(organization_id: UUID, user_id: UUID, *columns, now=None):
    return (
        active_assignment_query(organization_id, user_id, *columns, now=now)
        .join(RolePermission, RolePermission.role_id == Role.id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .where(Permission.status == "ACTIVE")
    )


def access_manifest(scopes) -> dict:
    """Retain direct scope boundaries; a navigation union is never an API grant."""
    organization_grants: set[str] = set()
    branch_grants: dict[str, set[str]] = {}
    navigation: set[str] = set()
    for code, branch_id in scopes:
        navigation.add(code)
        if branch_id is None:
            organization_grants.add(code)
        else:
            branch_grants.setdefault(str(branch_id), set()).add(code)
    return {
        "permission_codes": sorted(navigation),
        # Legacy field meant tenant-shared navigation, not organization authority.
        "organization_permission_codes": sorted(navigation),
        "organization_grants": sorted(organization_grants),
        "branch_grants": {key: sorted(value) for key, value in sorted(branch_grants.items())},
        "shared_customer_permission_codes": sorted(navigation & SHARED_CUSTOMER_PERMISSIONS),
    }


class AuthorizationService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_access_manifest(self, organization_id: UUID, user_id: UUID) -> dict:
        rows = (await self.session.execute(active_permission_query(
            organization_id, user_id, Permission.code, RoleAssignment.branch_id,
        ).distinct())).all()
        return access_manifest(rows)

    async def list_effective_permission_codes(self, organization_id: UUID, user_id: UUID) -> list[str]:
        """Navigation union only; protected operations must check their actual scope."""
        return (await self.get_access_manifest(organization_id, user_id))["permission_codes"]

    async def has_permission(
        self, organization_id: UUID, user_id: UUID, permission_code: str,
        branch_id: UUID | None = None,
    ) -> bool:
        code = permission_code.strip().upper()
        if not code:
            return False
        query = active_permission_query(organization_id, user_id, RoleAssignment.id).where(Permission.code == code)
        if branch_id is None:
            query = query.where(RoleAssignment.branch_id.is_(None))
        else:
            # Even an organization grant cannot operate at an inactive/foreign branch.
            requested_branch = aliased(Branch)
            branch_exists = select(requested_branch.id).where(
                requested_branch.id == branch_id,
                requested_branch.organization_id == organization_id,
                requested_branch.status == "ACTIVE",
            ).exists()
            query = query.where(
                branch_exists,
                or_(RoleAssignment.branch_id.is_(None), RoleAssignment.branch_id == branch_id),
            )
        return (await self.session.execute(query.limit(1))).scalar_one_or_none() is not None

    async def has_organization_permission(self, organization_id: UUID, user_id: UUID, permission_code: str) -> bool:
        """Legacy name: active-branch grants extend only to shared customer actions.

        Other codes require actual organization scope. This exception cannot be
        reused to promote a branch administrative grant into tenant authority.
        """
        code = permission_code.strip().upper()
        if code not in SHARED_CUSTOMER_PERMISSIONS:
            return await self.has_permission(organization_id, user_id, code)
        query = active_permission_query(organization_id, user_id, RoleAssignment.id).where(Permission.code == code)
        return (await self.session.execute(query.limit(1))).scalar_one_or_none() is not None

    async def list_organization_permission_codes(self, organization_id: UUID, user_id: UUID) -> list[str]:
        """Legacy navigation union. New callers should use explicit manifest scopes."""
        return (await self.get_access_manifest(organization_id, user_id))["organization_permission_codes"]

    async def can_assign_role(
        self,
        organization_id: UUID,
        actor_user_id: UUID,
        target_user_id: UUID,
        role_id: UUID,
        branch_id: UUID | None = None,
    ) -> bool:
        """
        Determine whether the actor can assign the specified role
        to the target user within the requested scope.
        """

        # ---------------------------------------------------------
        # 1. Actor must be an active user in this organization.
        # ---------------------------------------------------------
        actor_result = await self.session.execute(
            select(User.id).where(
                User.id == actor_user_id,
                User.organization_id == organization_id,
                User.status == "ACTIVE",
            )
        )

        if actor_result.scalar_one_or_none() is None:
            return False

        # ---------------------------------------------------------
        # 2. Target user must be an active user in this organization.
        # ---------------------------------------------------------
        target_result = await self.session.execute(
            select(User.id).where(
                User.id == target_user_id,
                User.organization_id == organization_id,
                User.status == "ACTIVE",
            )
        )

        if target_result.scalar_one_or_none() is None:
            return False

        from app.modules.organization.models.organization import Organization
        owner_id = (await self.session.execute(select(Organization.administrator_user_id).where(
            Organization.id == organization_id,
        ))).scalar_one_or_none()
        if target_user_id == owner_id:
            return False

        # ---------------------------------------------------------
        # 3. Target role must be active and organization-owned.
        #
        # For V1, delegated role assignment is limited to
        # organization-specific CUSTOM roles.
        # ---------------------------------------------------------
        role_result = await self.session.execute(
            select(Role).where(
                Role.id == role_id,
                Role.organization_id == organization_id,
                Role.status == "ACTIVE",
                Role.role_type == "CUSTOM",
            )
        )

        role = role_result.scalar_one_or_none()

        if role is None:
            return False

        # ---------------------------------------------------------
        # 4. Protected Organization Administrator role can never
        #    be assigned through the normal ROLE_ASSIGN permission.
        # ---------------------------------------------------------
        if role.code.upper() == PROTECTED_ROLE_CODE:
            return False

        # ---------------------------------------------------------
        # 5. Validate target branch.
        # ---------------------------------------------------------
        if branch_id is not None:
            branch_result = await self.session.execute(
                select(Branch.id).where(
                    Branch.id == branch_id,
                    Branch.organization_id == organization_id,
                )
            )

            if branch_result.scalar_one_or_none() is None:
                return False

        # ---------------------------------------------------------
        # 6. Actor must have ROLE_ASSIGN at the requested scope.
        #
        # branch_id=None:
        #     Actor must have organization-wide ROLE_ASSIGN.
        #
        # branch_id=<branch>:
        #     Actor may have organization-wide ROLE_ASSIGN
        #     or ROLE_ASSIGN for that specific branch.
        # ---------------------------------------------------------
        if not await self.has_permission(
            organization_id=organization_id,
            user_id=actor_user_id,
            permission_code="ROLE_ASSIGN",
            branch_id=branch_id,
        ):
            return False
        from app.modules.authorization.services.administration_policy import has_delegation_ceiling, role_permission_codes
        return await has_delegation_ceiling(
            self.session, organization_id, actor_user_id,
            await role_permission_codes(self.session, role_id), branch_id,
        )
