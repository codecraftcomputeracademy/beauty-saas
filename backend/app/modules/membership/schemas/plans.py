from decimal import Decimal
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator
from app.modules.billing.services.invoice_calculations import MAX_MONEY

class PackageComponentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service_id: UUID
    quantity: StrictInt = Field(ge=1, le=1000)
    allocated_value: Decimal = Field(ge=0, max_digits=12, decimal_places=2)

class PlanDefinitionIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Literal["MEMBERSHIP","PACKAGE"]
    name: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=2000)
    currency_code: str = Field(pattern="^[A-Z]{3}$")
    validity_days: StrictInt = Field(ge=1, le=3650)
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    discount_percent: Decimal = Field(default=Decimal("0"),ge=0,le=100,max_digits=5,decimal_places=2)
    eligible_branch_ids: list[UUID] = Field(min_length=1,max_length=100)
    components: list[PackageComponentIn] = Field(default_factory=list,max_length=100)

    @model_validator(mode="after")
    def consistent_terms(self):
        if len(set(self.eligible_branch_ids)) != len(self.eligible_branch_ids):
            raise ValueError("Choose each eligible branch once")
        if self.kind == "MEMBERSHIP":
            if self.components or self.discount_percent <= 0:
                raise ValueError("A membership needs a positive discount covering all services and no package quantities")
        else:
            if not self.components or self.discount_percent != 0:
                raise ValueError("A package needs service quantities and no membership discount")
            if len({item.service_id for item in self.components}) != len(self.components):
                raise ValueError("Choose each package service once")
            total = sum((item.allocated_value for item in self.components), Decimal("0"))
            if total > MAX_MONEY or total != self.price:
                raise ValueError("Package price must equal the total allocated value of its services")
        return self

class PlanCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    code: str = Field(pattern="^[A-Z0-9_]{1,50}$")
    definition: PlanDefinitionIn
    reason: str = Field(min_length=3,max_length=500)

class PlanPublishIn(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    expected_revision: StrictInt = Field(ge=1)
    definition: PlanDefinitionIn
    reason: str = Field(min_length=3,max_length=500)

class PlanStatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    expected_revision: StrictInt = Field(ge=1)
    status: Literal["ACTIVE","ARCHIVED"]
    reason: str = Field(min_length=3,max_length=500)
