"""add atomic branch inventory transfers"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "c2f6a9d1b840"
down_revision = "b7c4d2e9a610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_transfers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("destination_branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(14, 3), nullable=False),
        sa.Column("reason", sa.String(250), nullable=False),
        sa.Column("reference", sa.String(100), nullable=True),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("source_branch_id <> destination_branch_id", name="ck_inventory_transfers_distinct_branches"),
        sa.CheckConstraint("quantity > 0", name="ck_inventory_transfers_positive_quantity"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["source_branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_transfers_source_org"),
        sa.ForeignKeyConstraint(["destination_branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_transfers_destination_org"),
        sa.ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_inventory_transfers_product_org"),
        sa.ForeignKeyConstraint(["actor_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_transfers_actor_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_inventory_transfers_idempotency"),
    )
    op.create_index("ix_inventory_transfers_organization_id", "inventory_transfers", ["organization_id"])
    op.create_index("ix_inventory_transfers_source_branch_id", "inventory_transfers", ["source_branch_id"])
    op.create_index("ix_inventory_transfers_destination_branch_id", "inventory_transfers", ["destination_branch_id"])
    op.create_index("ix_inventory_transfers_product_id", "inventory_transfers", ["product_id"])
    op.create_index("ix_inventory_transfers_created_at", "inventory_transfers", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_inventory_transfers_created_at", table_name="inventory_transfers")
    op.drop_index("ix_inventory_transfers_product_id", table_name="inventory_transfers")
    op.drop_index("ix_inventory_transfers_destination_branch_id", table_name="inventory_transfers")
    op.drop_index("ix_inventory_transfers_source_branch_id", table_name="inventory_transfers")
    op.drop_index("ix_inventory_transfers_organization_id", table_name="inventory_transfers")
    op.drop_table("inventory_transfers")
