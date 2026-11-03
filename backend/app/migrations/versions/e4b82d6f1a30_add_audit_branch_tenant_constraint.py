"""enforce branch/organization ownership on configuration audit events"""
from alembic import op

revision = "e4b82d6f1a30"
down_revision = "d3a71c9e5f20"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_foreign_key(
        "fk_config_audit_branch_org", "configuration_audit_events", "branches",
        ["branch_id", "organization_id"], ["id", "organization_id"], ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_config_audit_branch_org", "configuration_audit_events", type_="foreignkey")
