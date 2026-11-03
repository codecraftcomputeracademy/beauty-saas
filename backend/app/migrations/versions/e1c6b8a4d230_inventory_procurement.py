"""add inventory suppliers, purchase orders and goods receipts"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "e1c6b8a4d230"
down_revision = "d5e8a2c1f930"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_suppliers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("supplier_code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("contact_name", sa.String(120), nullable=True),
        sa.Column("email", sa.String(254), nullable=True),
        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_inventory_suppliers_status"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "supplier_code", name="uq_inventory_suppliers_org_code"),
        sa.UniqueConstraint("id", "organization_id", name="uq_inventory_suppliers_id_org"),
    )
    op.create_index("ix_inventory_suppliers_organization_id", "inventory_suppliers", ["organization_id"])

    op.create_table(
        "inventory_purchase_orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_number", sa.String(50), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('ORDERED', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED')", name="ck_inventory_purchase_orders_status"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_purchase_orders_branch_org"),
        sa.ForeignKeyConstraint(["supplier_id", "organization_id"], ["inventory_suppliers.id", "inventory_suppliers.organization_id"], name="fk_inventory_purchase_orders_supplier_org"),
        sa.ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_purchase_orders_actor_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "order_number", name="uq_inventory_purchase_orders_number"),
        sa.UniqueConstraint("id", "organization_id", name="uq_inventory_purchase_orders_id_org"),
    )
    for column in ("organization_id", "branch_id", "supplier_id", "created_at"):
        op.create_index(f"ix_inventory_purchase_orders_{column}", "inventory_purchase_orders", [column])

    op.create_table(
        "inventory_purchase_order_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ordered_quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("received_quantity", sa.Numeric(14, 3), nullable=False),
        sa.CheckConstraint("ordered_quantity > 0", name="ck_inventory_po_lines_ordered_positive"),
        sa.CheckConstraint("received_quantity >= 0 AND received_quantity <= ordered_quantity", name="ck_inventory_po_lines_received_range"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["purchase_order_id", "organization_id"], ["inventory_purchase_orders.id", "inventory_purchase_orders.organization_id"], name="fk_inventory_po_lines_order_org"),
        sa.ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_inventory_po_lines_product_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("purchase_order_id", "product_id", name="uq_inventory_po_lines_order_product"),
        sa.UniqueConstraint("id", "organization_id", name="uq_inventory_po_lines_id_org"),
        sa.UniqueConstraint("id", "purchase_order_id", "organization_id", name="uq_inventory_po_lines_id_order_org"),
    )
    for column in ("organization_id", "purchase_order_id", "product_id"):
        op.create_index(f"ix_inventory_purchase_order_lines_{column}", "inventory_purchase_order_lines", [column])

    op.create_table(
        "inventory_goods_receipts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("receipt_number", sa.String(50), nullable=False),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("received_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["purchase_order_id", "organization_id"], ["inventory_purchase_orders.id", "inventory_purchase_orders.organization_id"], name="fk_inventory_goods_receipts_order_org"),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_goods_receipts_branch_org"),
        sa.ForeignKeyConstraint(["received_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_goods_receipts_actor_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_inventory_goods_receipts_idempotency"),
        sa.UniqueConstraint("organization_id", "receipt_number", name="uq_inventory_goods_receipts_number"),
        sa.UniqueConstraint("id", "organization_id", name="uq_inventory_goods_receipts_id_org"),
        sa.UniqueConstraint("id", "purchase_order_id", "organization_id", name="uq_inventory_goods_receipts_id_order_org"),
    )
    for column in ("organization_id", "purchase_order_id", "branch_id", "received_at"):
        op.create_index(f"ix_inventory_goods_receipts_{column}", "inventory_goods_receipts", [column])

    op.create_table(
        "inventory_goods_receipt_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("receipt_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purchase_order_line_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_goods_receipt_lines_positive_quantity"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["receipt_id", "purchase_order_id", "organization_id"], ["inventory_goods_receipts.id", "inventory_goods_receipts.purchase_order_id", "inventory_goods_receipts.organization_id"], name="fk_inventory_grn_lines_receipt_order_org"),
        sa.ForeignKeyConstraint(["purchase_order_line_id", "purchase_order_id", "organization_id"], ["inventory_purchase_order_lines.id", "inventory_purchase_order_lines.purchase_order_id", "inventory_purchase_order_lines.organization_id"], name="fk_inventory_grn_lines_order_line_org"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("organization_id", "receipt_id", "purchase_order_id", "purchase_order_line_id"):
        op.create_index(f"ix_inventory_goods_receipt_lines_{column}", "inventory_goods_receipt_lines", [column])

    op.execute(sa.text("""
        INSERT INTO permissions (id, code, name, description, module, status)
        VALUES
          (gen_random_uuid(), 'SUPPLIER_VIEW', 'View Suppliers', 'Allows viewing organization suppliers', 'INVENTORY', 'ACTIVE'),
          (gen_random_uuid(), 'SUPPLIER_CREATE', 'Create Suppliers', 'Allows creating organization suppliers', 'INVENTORY', 'ACTIVE'),
          (gen_random_uuid(), 'PURCHASE_ORDER_VIEW', 'View Purchase Orders', 'Allows viewing purchase orders in authorized branches', 'INVENTORY', 'ACTIVE'),
          (gen_random_uuid(), 'PURCHASE_ORDER_CREATE', 'Create Purchase Orders', 'Allows creating purchase orders in authorized branches', 'INVENTORY', 'ACTIVE'),
          (gen_random_uuid(), 'PURCHASE_ORDER_RECEIVE', 'Receive Purchase Orders', 'Allows recording goods receipts in authorized branches', 'INVENTORY', 'ACTIVE')
        ON CONFLICT (code) DO UPDATE SET
          name = EXCLUDED.name, description = EXCLUDED.description, module = EXCLUDED.module,
          status = 'ACTIVE', updated_at = now()
    """))


def downgrade() -> None:
    op.drop_table("inventory_goods_receipt_lines")
    op.drop_table("inventory_goods_receipts")
    op.drop_table("inventory_purchase_order_lines")
    op.drop_table("inventory_purchase_orders")
    op.drop_table("inventory_suppliers")
