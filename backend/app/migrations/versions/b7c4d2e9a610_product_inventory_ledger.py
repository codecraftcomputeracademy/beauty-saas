"""add product master and idempotent branch stock ledger"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "b7c4d2e9a610"
down_revision = ("1a2b3c4d5e6f", "5bd8c301e740")
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_product_categories_status"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "category_code", name="uq_product_categories_org_code"),
        sa.UniqueConstraint("id", "organization_id", name="uq_product_categories_id_org"),
    )
    op.create_index("ix_product_categories_organization_id", "product_categories", ["organization_id"])

    op.create_table(
        "products",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("product_code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("product_type", sa.String(20), nullable=False),
        sa.Column("unit_of_measure", sa.String(20), nullable=False),
        sa.Column("barcode", sa.String(100), nullable=True),
        sa.Column("reorder_level", sa.Numeric(14, 3), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("product_type IN ('RETAIL', 'BACKBAR')", name="ck_products_type"),
        sa.CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_products_status"),
        sa.CheckConstraint("reorder_level >= 0", name="ck_products_reorder_level"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["category_id", "organization_id"], ["product_categories.id", "product_categories.organization_id"], name="fk_products_category_same_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "product_code", name="uq_products_org_code"),
        sa.UniqueConstraint("organization_id", "barcode", name="uq_products_org_barcode"),
        sa.UniqueConstraint("id", "organization_id", name="uq_products_id_org"),
    )
    op.create_index("ix_products_organization_id", "products", ["organization_id"])
    op.create_index("ix_products_category_id", "products", ["category_id"])

    op.create_table(
        "branch_product_balances",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity_on_hand", sa.Numeric(14, 3), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity_on_hand >= 0", name="ck_branch_product_balances_nonnegative"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_branch_product_balances_branch_org"),
        sa.ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_branch_product_balances_product_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "branch_id", "product_id", name="uq_branch_product_balances_scope"),
    )
    op.create_index("ix_branch_product_balances_organization_id", "branch_product_balances", ["organization_id"])
    op.create_index("ix_branch_product_balances_branch_id", "branch_product_balances", ["branch_id"])
    op.create_index("ix_branch_product_balances_product_id", "branch_product_balances", ["product_id"])

    op.create_table(
        "inventory_movements",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("movement_type", sa.String(20), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(14, 3), nullable=False),
        sa.Column("quantity_after", sa.Numeric(14, 3), nullable=False),
        sa.Column("reason", sa.String(250), nullable=False),
        sa.Column("reference", sa.String(100), nullable=True),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity_delta <> 0", name="ck_inventory_movements_nonzero_delta"),
        sa.CheckConstraint("quantity_after >= 0", name="ck_inventory_movements_nonnegative_balance"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_movements_branch_org"),
        sa.ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_inventory_movements_product_org"),
        sa.ForeignKeyConstraint(["actor_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_movements_actor_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_inventory_movements_idempotency"),
    )
    op.create_index("ix_inventory_movements_organization_id", "inventory_movements", ["organization_id"])
    op.create_index("ix_inventory_movements_branch_id", "inventory_movements", ["branch_id"])
    op.create_index("ix_inventory_movements_product_id", "inventory_movements", ["product_id"])
    op.create_index("ix_inventory_movements_created_at", "inventory_movements", ["created_at"])

    op.execute(sa.text("""
        INSERT INTO permissions (id, code, name, description, module, status)
        VALUES
          (gen_random_uuid(), 'PRODUCT_VIEW', 'View Products', 'Allows viewing the organization product catalogue', 'PRODUCT', 'ACTIVE'),
          (gen_random_uuid(), 'PRODUCT_CREATE', 'Create Products', 'Allows creating organization products and categories', 'PRODUCT', 'ACTIVE')
        ON CONFLICT (code) DO UPDATE SET
          name = EXCLUDED.name,
          description = EXCLUDED.description,
          module = EXCLUDED.module,
          status = 'ACTIVE',
          updated_at = now()
    """))


def downgrade() -> None:
    op.drop_table("inventory_movements")
    op.drop_table("branch_product_balances")
    op.drop_table("products")
    op.drop_table("product_categories")
