"""add traceable supplier stock returns"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "71b5c9d3e240"
down_revision = "9c2f6a1b7d40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_supplier_returns",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("return_number", sa.String(50), nullable=False),
        sa.Column("reason", sa.String(250), nullable=False),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("returned_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("returned_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["purchase_order_id", "organization_id"], ["inventory_purchase_orders.id", "inventory_purchase_orders.organization_id"], name="fk_inventory_supplier_returns_order_org"),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_supplier_returns_branch_org"),
        sa.ForeignKeyConstraint(["returned_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_supplier_returns_actor_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_inventory_supplier_returns_idempotency"),
        sa.UniqueConstraint("organization_id", "return_number", name="uq_inventory_supplier_returns_number"),
        sa.UniqueConstraint("id", "purchase_order_id", "organization_id", name="uq_inventory_supplier_returns_id_order_org"),
    )
    for column in ("organization_id", "purchase_order_id", "branch_id", "returned_at"):
        op.create_index(f"ix_inventory_supplier_returns_{column}", "inventory_supplier_returns", [column])

    op.create_table(
        "inventory_supplier_return_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("return_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purchase_order_line_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_supplier_return_lines_positive_quantity"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["return_id", "purchase_order_id", "organization_id"], ["inventory_supplier_returns.id", "inventory_supplier_returns.purchase_order_id", "inventory_supplier_returns.organization_id"], name="fk_inventory_supplier_return_lines_return_org"),
        sa.ForeignKeyConstraint(["purchase_order_line_id", "purchase_order_id", "organization_id"], ["inventory_purchase_order_lines.id", "inventory_purchase_order_lines.purchase_order_id", "inventory_purchase_order_lines.organization_id"], name="fk_inventory_supplier_return_lines_po_line_org"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("organization_id", "return_id", "purchase_order_id", "purchase_order_line_id"):
        op.create_index(f"ix_inventory_supplier_return_lines_{column}", "inventory_supplier_return_lines", [column])

    op.execute(sa.text("""
        INSERT INTO permissions (id, code, name, description, module, status)
        VALUES
          (gen_random_uuid(), 'SUPPLIER_RETURN_VIEW', 'View Supplier Returns', 'Allows viewing supplier returns in authorized branches', 'INVENTORY', 'ACTIVE'),
          (gen_random_uuid(), 'SUPPLIER_RETURN_CREATE', 'Create Supplier Returns', 'Allows posting supplier returns in authorized branches', 'INVENTORY', 'ACTIVE')
        ON CONFLICT (code) DO UPDATE SET
          name = EXCLUDED.name, description = EXCLUDED.description, module = EXCLUDED.module,
          status = 'ACTIVE', updated_at = now()
    """))


def downgrade() -> None:
    op.drop_table("inventory_supplier_return_lines")
    op.drop_table("inventory_supplier_returns")
