"""add forced password change flag for users

Revision ID: 1a2b3c4d5e6f
Revises: f6a7b8c9d012
"""
from alembic import op
import sqlalchemy as sa

revision = "1a2b3c4d5e6f"
down_revision = "f6a7b8c9d012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("force_password_change", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("users", "force_password_change")
