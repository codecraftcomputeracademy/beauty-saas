from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.authorization.models.permission import Permission
from app.modules.authorization.models.role import Role
from app.modules.authorization.models.role_assignment import RoleAssignment
from app.modules.authorization.models.role_permission import RolePermission
from app.modules.identity.models.user import User
from app.modules.organization.models.branch import Branch


PROTECTED_ROLE_CODE = "ORGANIZATION_ADMINISTRATOR"


class AuthorizationService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def has_permission(
        self,
        organization_id: UUID,
        user_id: UUID,
        permission_code: str,
        branch_id: UUID | None = None,
    ) -> bool:
        permission_code = permission_code.strip().upper()

        if not permission_code:
            return False

        # 1. User must belong to the requested organization.
        user_result = await self.session.execute(
            select(User.id).where(
                User.id == user_id,
                User.organization_id == organization_id,
                User.status == "ACTIVE",
            )
        )

        if user_result.scalar_one_or_none() is None:
            return False

        # 2. If a branch is supplied, it must belong to the organization.
        if branch_id is not None:
            branch_result = await self.session.execute(
                select(Branch.id).where(
                    Branch.id == branch_id,
                    Branch.organization_id == organization_id,
                )
            )

            if branch_result.scalar_one_or_none() is None:
                return False

        # 3. Permission must exist and be active.
        permission_result = await self.session.execute(
            select(Permission.id).where(
                Permission.code == permission_code,
                Permission.status == "ACTIVE",
            )
        )

        permission_id = permission_result.scalar_one_or_none()

        if permission_id is None:
            return False

        # 4. Find an applicable active role assignment.
        #
        # An organization-wide assignment (branch_id IS NULL)
        # applies to all branches in that organization.
        #
        # A branch-specific assignment applies only to that branch.
        now = datetime.now(timezone.utc)

        assignment_query = (
            select(RoleAssignment.id)
            .join(
                Role,
                Role.id == RoleAssignment.role_id,
            )
            .join(
                RolePermission,
                RolePermission.role_id == Role.id,
            )
            .where(
                RoleAssignment.organization_id == organization_id,
                RoleAssignment.user_id == user_id,
                RoleAssignment.status == "ACTIVE",
                (
                    RoleAssignment.valid_from.is_(None)
                    | (RoleAssignment.valid_from <= now)
                ),
                (
                    RoleAssignment.valid_until.is_(None)
                    | (RoleAssignment.valid_until >= now)
                ),
                Role.status == "ACTIVE",
                RolePermission.permission_id == permission_id,

                # Tenant safety:
                # system roles are global definitions,
                # custom roles must belong to this organization.
                or_(
                    Role.organization_id.is_(None),
                    Role.organization_id == organization_id,
                ),
            )
        )

        if branch_id is None:
            assignment_query = assignment_query.where(
                RoleAssignment.branch_id.is_(None)
            )
        else:
            assignment_query = assignment_query.where(
                (
                    RoleAssignment.branch_id.is_(None)
                )
                | (
                    RoleAssignment.branch_id == branch_id
                )
            )

        result = await self.session.execute(
            assignment_query.limit(1)
        )

        return result.scalar_one_or_none() is not None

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
        return await self.has_permission(
            organization_id=organization_id,
            user_id=actor_user_id,
            permission_code="ROLE_ASSIGN",
            branch_id=branch_id,
        )
