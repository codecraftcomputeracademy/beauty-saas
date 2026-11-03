from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class RoleAssignmentCreateRequest(BaseModel):
    target_user_id: UUID
    role_id: UUID
    branch_id: UUID | None = None


class RoleAssignmentStatusRequest(BaseModel):
    status: str


class RoleAssignmentUpdateRequest(BaseModel):
    role_id: UUID
    branch_id: UUID | None = None


class RoleAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    user_id: UUID
    role_id: UUID
    branch_id: UUID | None
    status: str
    valid_from: datetime | None
    valid_until: datetime | None
    created_at: datetime
    updated_at: datetime
