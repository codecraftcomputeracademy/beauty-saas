from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ExternalProfileInput(BaseModel):
    display_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=30)
    affiliation: str | None = Field(default=None, max_length=200)
    relationship_type: str | None = Field(default=None, max_length=50)


class UserCreateRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=128)
    external_profile: ExternalProfileInput | None = None


class UserUpdateRequest(BaseModel):
    username: str | None = Field(default=None, min_length=1, max_length=100)


class UserStatusRequest(BaseModel):
    status: str = Field(min_length=1, max_length=20)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class AdminPasswordResetRequest(BaseModel):
    temporary_password: str = Field(min_length=8, max_length=128)
    actor_password: str = Field(min_length=1, max_length=128, repr=False)
    force_password_change: Literal[True] = True


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    username: str
    principal_type: Literal["EMPLOYEE", "EXTERNAL"]
    status: str
    force_password_change: bool
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime
