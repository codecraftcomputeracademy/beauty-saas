from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger, Index, FetchedValue,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class BranchProductBalance(Base):
    __tablename__ = "branch_product_balances"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_branch_product_balances_branch_org"),
        ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_branch_product_balances_product_org"),
        UniqueConstraint("organization_id", "branch_id", "product_id", name="uq_branch_product_balances_scope"),
        CheckConstraint("quantity_on_hand >= 0", name="ck_branch_product_balances_nonnegative"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    product_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    quantity_on_hand: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"))
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="0", server_onupdate=FetchedValue())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class InventoryMovement(Base):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_movements_branch_org"),
        ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_inventory_movements_product_org"),
        ForeignKeyConstraint(["actor_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_movements_actor_org"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_inventory_movements_idempotency"),
        Index("ix_inventory_movements_scope", "organization_id", "branch_id", "product_id"),
        CheckConstraint("quantity_delta <> 0", name="ck_inventory_movements_nonzero_delta"),
        CheckConstraint("quantity_after >= 0", name="ck_inventory_movements_nonnegative_balance"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    product_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    quantity_after: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    reason: Mapped[str] = mapped_column(String(250), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    idempotency_key: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    actor_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
