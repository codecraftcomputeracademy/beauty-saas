"""add audited inventory cycle counts"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "d5e8a2c1f930"
down_revision = "c2f6a9d1b840"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_counts",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity_system", sa.Numeric(14, 3), nullable=False),
        sa.Column("quantity_counted", sa.Numeric(14, 3), nullable=False),
        sa.Column("variance", sa.Numeric(14, 3), nullable=False),
        sa.Column("reason", sa.String(250), nullable=False),
        sa.Column("reference", sa.String(100), nullable=True),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("quantity_system >= 0", name="ck_inventory_counts_system_nonnegative"),
        sa.CheckConstraint("quantity_counted >= 0", name="ck_inventory_counts_counted_nonnegative"),
        sa.CheckConstraint("variance = quantity_counted - quantity_system", name="ck_inventory_counts_variance_matches"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_counts_branch_org"),
        sa.ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_inventory_counts_product_org"),
        sa.ForeignKeyConstraint(["actor_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_counts_actor_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_inventory_counts_idempotency"),
    )
    op.create_index("ix_inventory_counts_organization_id", "inventory_counts", ["organization_id"])
    op.create_index("ix_inventory_counts_branch_id", "inventory_counts", ["branch_id"])
    op.create_index("ix_inventory_counts_product_id", "inventory_counts", ["product_id"])
    op.create_index("ix_inventory_counts_created_at", "inventory_counts", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_inventory_counts_created_at", table_name="inventory_counts")
    op.drop_index("ix_inventory_counts_product_id", table_name="inventory_counts")
    op.drop_index("ix_inventory_counts_branch_id", table_name="inventory_counts")
    op.drop_index("ix_inventory_counts_organization_id", table_name="inventory_counts")
    op.drop_table("inventory_counts")
