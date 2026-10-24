from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ServicePriceCreateRequest(BaseModel):
    service_id: UUID
    branch_id: UUID | None = None
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    effective_from: datetime | None = None

    @field_validator("effective_from")
    @classmethod
    def validate_effective_from(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        if value is not None and (
            value.tzinfo is None or value.utcoffset() is None
        ):
            raise ValueError("effective_from must include a timezone")
        return value


class ServicePriceEndRequest(BaseModel):
    effective_until: datetime | None = None

    @field_validator("effective_until")
    @classmethod
    def validate_effective_until(
        cls,
        value: datetime | None,
    ) -> datetime | None:
        if value is not None and (
            value.tzinfo is None or value.utcoffset() is None
        ):
            raise ValueError("effective_until must include a timezone")
        return value


class ServicePriceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    service_id: UUID
    branch_id: UUID | None
    price: Decimal
    effective_from: datetime
    effective_until: datetime | None
    created_at: datetime