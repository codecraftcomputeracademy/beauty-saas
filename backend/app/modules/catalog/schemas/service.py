
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ServiceCreateRequest(BaseModel):
    category_id: UUID
    service_audience_id: UUID | None = None
    branch_id: UUID | None = None
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=150)
    description: str | None = None
    duration_minutes: int = Field(gt=0)


class ServiceUpdateRequest(BaseModel):
    category_id: UUID | None = None
    service_audience_id: UUID | None = None
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    duration_minutes: int | None = Field(default=None, gt=0)


class ServiceStatusRequest(BaseModel):
    status: str = Field(min_length=1, max_length=20)


class ServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    category_id: UUID
    service_audience_id: UUID
    branch_id: UUID | None = None
    code: str
    name: str
    description: str | None
    duration_minutes: int
    status: str
    created_at: datetime
    updated_at: datetime
