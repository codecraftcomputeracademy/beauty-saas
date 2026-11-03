"""add branch retail prices and atomic product invoice lines"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "a3d7f9c2b510"
down_revision = "e1c6b8a4d230"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "branch_product_prices",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("price >= 0", name="ck_branch_product_prices_nonnegative"),
        sa.CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_branch_product_prices_status"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_branch_product_prices_branch_org"),
        sa.ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_branch_product_prices_product_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "branch_id", "product_id", name="uq_branch_product_prices_scope"),
    )
    for column in ("organization_id", "branch_id", "product_id"):
        op.create_index(f"ix_branch_product_prices_{column}", "branch_product_prices", [column])

    op.add_column("invoices", sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("invoices", sa.Column("request_hash", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_invoices_idempotency", "invoices", ["organization_id", "idempotency_key"])

    op.alter_column("invoice_lines", "branch_service_id", existing_type=postgresql.UUID(as_uuid=True), nullable=True)
    op.add_column("invoice_lines", sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_index("ix_invoice_lines_product_id", "invoice_lines", ["product_id"])
    op.create_foreign_key("fk_invoice_lines_product_org", "invoice_lines", "products", ["product_id", "organization_id"], ["id", "organization_id"])
    op.create_check_constraint(
        "ck_invoice_lines_single_item_type", "invoice_lines",
        "(branch_service_id IS NOT NULL AND product_id IS NULL) OR (branch_service_id IS NULL AND product_id IS NOT NULL)",
    )

    op.execute(sa.text("""
        INSERT INTO permissions (id, code, name, description, module, status)
        VALUES
          (gen_random_uuid(), 'PRODUCT_SELL', 'Sell Retail Products', 'Allows selling retail products through branch POS', 'INVENTORY', 'ACTIVE'),
          (gen_random_uuid(), 'PRODUCT_PRICE_MANAGE', 'Manage Branch Product Prices', 'Allows maintaining branch retail selling prices', 'INVENTORY', 'ACTIVE')
        ON CONFLICT (code) DO UPDATE SET
          name = EXCLUDED.name, description = EXCLUDED.description, module = EXCLUDED.module,
          status = 'ACTIVE', updated_at = now()
    """))


def downgrade() -> None:
    op.drop_constraint("ck_invoice_lines_single_item_type", "invoice_lines", type_="check")
    op.drop_constraint("fk_invoice_lines_product_org", "invoice_lines", type_="foreignkey")
    op.drop_index("ix_invoice_lines_product_id", table_name="invoice_lines")
    op.drop_column("invoice_lines", "product_id")
    op.alter_column("invoice_lines", "branch_service_id", existing_type=postgresql.UUID(as_uuid=True), nullable=False)
    op.drop_constraint("uq_invoices_idempotency", "invoices", type_="unique")
    op.drop_column("invoices", "request_hash")
    op.drop_column("invoices", "idempotency_key")
    op.drop_table("branch_product_prices")
