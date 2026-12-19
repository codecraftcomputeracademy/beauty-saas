from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

class BenefitPurchaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_id: UUID
    plan_version_id: UUID
    quote_hash: str = Field(pattern="^[a-f0-9]{64}$")

class PurchaseQuoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    branch_id: UUID
    customer_id: UUID
    plan_id: UUID
