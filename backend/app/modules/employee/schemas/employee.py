
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


EmployeeStatus = Literal["ACTIVE", "INACTIVE"]


class EmployeeCreate(BaseModel):
    employee_code: str = Field(min_length=1, max_length=50)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    display_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=320)
    status: EmployeeStatus = "ACTIVE"
    joined_on: date | None = None


class EmployeeUpdate(BaseModel):
    employee_code: str | None = Field(
        default=None, min_length=1, max_length=50
    )
    first_name: str | None = Field(
        default=None, min_length=1, max_length=100
    )
    last_name: str | None = Field(default=None, max_length=100)
    display_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=320)
    status: EmployeeStatus | None = None
    joined_on: date | None = None


class EmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    employee_code: str
    first_name: str
    last_name: str | None
    display_name: str | None
    phone: str | None
    email: str | None
    status: str
    joined_on: date | None
    created_at: datetime
    updated_at: datetime
