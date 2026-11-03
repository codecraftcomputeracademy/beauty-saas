"""add multi-product inventory count sessions"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "c4a7d2e9b610"
down_revision = "71b5c9d3e240"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inventory_count_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("count_number", sa.String(50), nullable=False),
        sa.Column("reason", sa.String(250), nullable=False),
        sa.Column("reference", sa.String(100), nullable=True),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_inventory_count_sessions_branch_org"),
        sa.ForeignKeyConstraint(["actor_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_inventory_count_sessions_actor_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "idempotency_key", name="uq_inventory_count_sessions_idempotency"),
        sa.UniqueConstraint("organization_id", "count_number", name="uq_inventory_count_sessions_number"),
        sa.UniqueConstraint("id", "organization_id", name="uq_inventory_count_sessions_id_org"),
    )
    for column in ("organization_id", "branch_id", "created_at"):
        op.create_index(f"ix_inventory_count_sessions_{column}", "inventory_count_sessions", [column])

    op.add_column("inventory_counts", sa.Column("count_session_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_index("ix_inventory_counts_count_session_id", "inventory_counts", ["count_session_id"])
    op.create_foreign_key(
        "fk_inventory_counts_session_org", "inventory_counts", "inventory_count_sessions",
        ["count_session_id", "organization_id"], ["id", "organization_id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_inventory_counts_session_org", "inventory_counts", type_="foreignkey")
    op.drop_index("ix_inventory_counts_count_session_id", table_name="inventory_counts")
    op.drop_column("inventory_counts", "count_session_id")
    op.drop_table("inventory_count_sessions")
