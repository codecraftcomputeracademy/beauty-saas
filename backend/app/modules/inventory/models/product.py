from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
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


class ProductCategory(Base):
    __tablename__ = "product_categories"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_product_categories_status"),
        UniqueConstraint("organization_id", "category_code", name="uq_product_categories_org_code"),
        UniqueConstraint("id", "organization_id", name="uq_product_categories_id_org"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    category_code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint("product_type IN ('RETAIL', 'BACKBAR')", name="ck_products_type"),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_products_status"),
        CheckConstraint("reorder_level >= 0", name="ck_products_reorder_level"),
        ForeignKeyConstraint(
            ["category_id", "organization_id"],
            ["product_categories.id", "product_categories.organization_id"],
            name="fk_products_category_same_org",
        ),
        UniqueConstraint("organization_id", "product_code", name="uq_products_org_code"),
        UniqueConstraint("organization_id", "barcode", name="uq_products_org_barcode"),
        UniqueConstraint("id", "organization_id", name="uq_products_id_org"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    category_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True, index=True)
    product_code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    product_type: Mapped[str] = mapped_column(String(20), nullable=False, default="RETAIL")
    unit_of_measure: Mapped[str] = mapped_column(String(20), nullable=False, default="EA")
    barcode: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reorder_level: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class BranchProductPrice(Base):
    __tablename__ = "branch_product_prices"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_branch_product_prices_branch_org"),
        ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_branch_product_prices_product_org"),
        UniqueConstraint("organization_id", "branch_id", "product_id", name="uq_branch_product_prices_scope"),
        CheckConstraint("price >= 0", name="ck_branch_product_prices_nonnegative"),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_branch_product_prices_status"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    product_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
