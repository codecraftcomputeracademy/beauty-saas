
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


EmployeeStatus = Literal["ACTIVE", "INACTIVE"]


class EmployeeLoginCreate(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    temporary_password: str = Field(min_length=8, max_length=128)


class EmployeeRehireRequest(EmployeeLoginCreate):
    joined_on: date | None = None
    employment_type: str | None = Field(default=None, max_length=30)
    department: str | None = Field(default=None, max_length=100)
    reporting_manager_id: UUID | None = None
    probation_end_date: date | None = None
    confirmation_date: date | None = None


class EmployeeCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    employee_code: str = Field(min_length=1, max_length=50)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    display_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=320)
    status: EmployeeStatus = "ACTIVE"
    joined_on: date | None = None
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=30)
    alternate_phone: str | None = Field(default=None, max_length=30)
    address_line_1: str | None = Field(default=None, max_length=250)
    address_line_2: str | None = Field(default=None, max_length=250)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    employment_type: str | None = Field(default=None, max_length=30)
    reporting_manager_id: UUID | None = None
    department: str | None = Field(default=None, max_length=100)
    probation_end_date: date | None = None
    confirmation_date: date | None = None
    exit_date: date | None = None
    exit_reason: str | None = None
    notes: str | None = None
    login_account: EmployeeLoginCreate | None = None


class EmployeeUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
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
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=30)
    alternate_phone: str | None = Field(default=None, max_length=30)
    address_line_1: str | None = Field(default=None, max_length=250)
    address_line_2: str | None = Field(default=None, max_length=250)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    employment_type: str | None = Field(default=None, max_length=30)
    reporting_manager_id: UUID | None = None
    department: str | None = Field(default=None, max_length=100)
    probation_end_date: date | None = None
    confirmation_date: date | None = None
    exit_date: date | None = None
    exit_reason: str | None = None
    notes: str | None = None


class EmployeeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID | None = None
    employee_code: str
    first_name: str
    last_name: str | None
    display_name: str | None
    phone: str | None
    email: str | None
    status: str
    joined_on: date | None
    date_of_birth: date | None = None
    gender: str | None = None
    alternate_phone: str | None = None
    address_line_1: str | None = None
    address_line_2: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country_code: str = "IN"
    employment_type: str | None = None
    reporting_manager_id: UUID | None = None
    department: str | None = None
    probation_end_date: date | None = None
    confirmation_date: date | None = None
    exit_date: date | None = None
    exit_reason: str | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime
