"""create capability catalogue and organization/branch configuration foundation"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c7d91e4a2b60"
down_revision = "3a8c1f7d9b20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "capability_definitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("capability_key", sa.String(length=100), nullable=False),
        sa.Column("group_key", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("classification", sa.String(length=20), server_default="OPTIONAL", nullable=False),
        sa.Column("branch_override_allowed", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("classification IN ('CORE', 'OPTIONAL')", name="ck_capability_definitions_classification"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("capability_key", name="uq_capability_definitions_key"),
    )
    op.create_index("ix_capability_definitions_capability_key", "capability_definitions", ["capability_key"])
    op.create_index("ix_capability_definitions_group_key", "capability_definitions", ["group_key"])

    op.create_table(
        "capability_dependencies",
        sa.Column("capability_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("depends_on_capability_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("capability_id <> depends_on_capability_id", name="ck_capability_dependency_not_self"),
        sa.ForeignKeyConstraint(["capability_id"], ["capability_definitions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["depends_on_capability_id"], ["capability_definitions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("capability_id", "depends_on_capability_id"),
    )

    op.create_table(
        "organization_capabilities",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("capability_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("configured_state", sa.String(length=20), server_default="ENABLED", nullable=False),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("configured_state IN ('ENABLED', 'DISABLED')", name="ck_org_capabilities_state"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["capability_id"], ["capability_definitions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "capability_id", name="uq_org_capabilities_org_capability"),
    )
    op.create_index("ix_organization_capabilities_organization_id", "organization_capabilities", ["organization_id"])
    op.create_index("ix_organization_capabilities_capability_id", "organization_capabilities", ["capability_id"])

    op.create_table(
        "branch_capability_overrides",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("capability_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("configured_state", sa.String(length=20), nullable=False),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("configured_state IN ('ENABLED', 'DISABLED')", name="ck_branch_capability_override_state"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_branch_capability_override_branch_org", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["capability_id"], ["capability_definitions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("branch_id", "capability_id", name="uq_branch_capability_override"),
    )
    op.create_index("ix_branch_capability_overrides_organization_id", "branch_capability_overrides", ["organization_id"])
    op.create_index("ix_branch_capability_overrides_branch_id", "branch_capability_overrides", ["branch_id"])
    op.create_index("ix_branch_capability_overrides_capability_id", "branch_capability_overrides", ["capability_id"])


def downgrade() -> None:
    op.drop_index("ix_branch_capability_overrides_capability_id", table_name="branch_capability_overrides")
    op.drop_index("ix_branch_capability_overrides_branch_id", table_name="branch_capability_overrides")
    op.drop_index("ix_branch_capability_overrides_organization_id", table_name="branch_capability_overrides")
    op.drop_table("branch_capability_overrides")
    op.drop_index("ix_organization_capabilities_capability_id", table_name="organization_capabilities")
    op.drop_index("ix_organization_capabilities_organization_id", table_name="organization_capabilities")
    op.drop_table("organization_capabilities")
    op.drop_table("capability_dependencies")
    op.drop_index("ix_capability_definitions_group_key", table_name="capability_definitions")
    op.drop_index("ix_capability_definitions_capability_key", table_name="capability_definitions")
    op.drop_table("capability_definitions")
