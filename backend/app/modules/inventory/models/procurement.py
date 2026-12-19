from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Supplier(Base):
    __tablename__ = "inventory_suppliers"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_inventory_suppliers_status"),
        UniqueConstraint("organization_id", "supplier_code", name="uq_inventory_suppliers_org_code"),
        UniqueConstraint("id", "organization_id", name="uq_inventory_suppliers_id_org"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    supplier_code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    contact_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class PurchaseOrder(Base):
    __tablename__ = "inventory_purchase_orders"
    __table_args__ = (
        CheckConstraint("status IN ('ORDERED', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED', 'CLOSED')", name="ck_inventory_purchase_orders_status"),
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_purchase_orders_branch_org"),
        ForeignKeyConstraint(["supplier_id", "organization_id"], ["inventory_suppliers.id", "inventory_suppliers.organization_id"], name="fk_inventory_purchase_orders_supplier_org"),
        ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_purchase_orders_actor_org"),
        UniqueConstraint("organization_id", "order_number", name="uq_inventory_purchase_orders_number"),
        UniqueConstraint("id", "organization_id", name="uq_inventory_purchase_orders_id_org"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    supplier_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    supplier_name_snapshot: Mapped[str] = mapped_column(String(180), nullable=False)
    order_number: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="ORDERED")
    close_reason: Mapped[str | None] = mapped_column(String(250), nullable=True)
    created_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)


class PurchaseOrderLine(Base):
    __tablename__ = "inventory_purchase_order_lines"
    __table_args__ = (
        CheckConstraint("ordered_quantity > 0", name="ck_inventory_po_lines_ordered_positive"),
        CheckConstraint("received_quantity >= 0 AND received_quantity <= ordered_quantity", name="ck_inventory_po_lines_received_range"),
        ForeignKeyConstraint(["purchase_order_id", "organization_id"], ["inventory_purchase_orders.id", "inventory_purchase_orders.organization_id"], name="fk_inventory_po_lines_order_org"),
        ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_inventory_po_lines_product_org"),
        UniqueConstraint("purchase_order_id", "product_id", name="uq_inventory_po_lines_order_product"),
        UniqueConstraint("id", "organization_id", name="uq_inventory_po_lines_id_org"),
        UniqueConstraint("id", "purchase_order_id", "organization_id", name="uq_inventory_po_lines_id_order_org"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    purchase_order_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    product_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    ordered_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
    received_quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False, default=Decimal("0"))


class GoodsReceipt(Base):
    __tablename__ = "inventory_goods_receipts"
    __table_args__ = (
        ForeignKeyConstraint(["purchase_order_id", "organization_id"], ["inventory_purchase_orders.id", "inventory_purchase_orders.organization_id"], name="fk_inventory_goods_receipts_order_org"),
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_goods_receipts_branch_org"),
        ForeignKeyConstraint(["received_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_goods_receipts_actor_org"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_inventory_goods_receipts_idempotency"),
        UniqueConstraint("organization_id", "receipt_number", name="uq_inventory_goods_receipts_number"),
        UniqueConstraint("id", "organization_id", name="uq_inventory_goods_receipts_id_org"),
        UniqueConstraint("id", "purchase_order_id", "organization_id", name="uq_inventory_goods_receipts_id_order_org"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    purchase_order_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    receipt_number: Mapped[str] = mapped_column(String(50), nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    received_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)


class GoodsReceiptLine(Base):
    __tablename__ = "inventory_goods_receipt_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_inventory_goods_receipt_lines_positive_quantity"),
        ForeignKeyConstraint(["receipt_id", "purchase_order_id", "organization_id"], ["inventory_goods_receipts.id", "inventory_goods_receipts.purchase_order_id", "inventory_goods_receipts.organization_id"], name="fk_inventory_grn_lines_receipt_order_org"),
        ForeignKeyConstraint(["purchase_order_line_id", "purchase_order_id", "organization_id"], ["inventory_purchase_order_lines.id", "inventory_purchase_order_lines.purchase_order_id", "inventory_purchase_order_lines.organization_id"], name="fk_inventory_grn_lines_order_line_org"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    receipt_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    purchase_order_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    purchase_order_line_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)


class SupplierReturn(Base):
    __tablename__ = "inventory_supplier_returns"
    __table_args__ = (
        ForeignKeyConstraint(["purchase_order_id", "organization_id"], ["inventory_purchase_orders.id", "inventory_purchase_orders.organization_id"], name="fk_inventory_supplier_returns_order_org"),
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_supplier_returns_branch_org"),
        ForeignKeyConstraint(["returned_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_supplier_returns_actor_org"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_inventory_supplier_returns_idempotency"),
        UniqueConstraint("organization_id", "return_number", name="uq_inventory_supplier_returns_number"),
        UniqueConstraint("id", "purchase_order_id", "organization_id", name="uq_inventory_supplier_returns_id_order_org"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    purchase_order_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    return_number: Mapped[str] = mapped_column(String(50), nullable=False)
    reason: Mapped[str] = mapped_column(String(250), nullable=False)
    idempotency_key: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    returned_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    returned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)


class SupplierReturnLine(Base):
    __tablename__ = "inventory_supplier_return_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_inventory_supplier_return_lines_positive_quantity"),
        ForeignKeyConstraint(["return_id", "purchase_order_id", "organization_id"], ["inventory_supplier_returns.id", "inventory_supplier_returns.purchase_order_id", "inventory_supplier_returns.organization_id"], name="fk_inventory_supplier_return_lines_return_org"),
        ForeignKeyConstraint(["purchase_order_line_id", "purchase_order_id", "organization_id"], ["inventory_purchase_order_lines.id", "inventory_purchase_order_lines.purchase_order_id", "inventory_purchase_order_lines.organization_id"], name="fk_inventory_supplier_return_lines_po_line_org"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    return_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    purchase_order_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    purchase_order_line_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3), nullable=False)
