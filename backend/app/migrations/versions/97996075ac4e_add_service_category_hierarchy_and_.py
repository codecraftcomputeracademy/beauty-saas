"""add service category hierarchy and seeded flag

Revision ID: 97996075ac4e
Revises: dd2083ad38f5
Create Date: 2026-10-07 10:34:26.038041

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "97996075ac4e"
down_revision: Union[str, Sequence[str], None] = "dd2083ad38f5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "service_categories",
        sa.Column(
            "parent_category_id",
            sa.UUID(),
            nullable=True,
        ),
    )

    op.add_column(
        "service_categories",
        sa.Column(
            "is_system_seeded",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
    )

    op.create_index(
        "ix_service_categories_parent_category_id",
        "service_categories",
        ["parent_category_id"],
        unique=False,
    )

    op.create_foreign_key(
        "fk_service_categories_parent_category_id",
        "service_categories",
        "service_categories",
        ["parent_category_id"],
        ["id"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        "fk_service_categories_parent_category_id",
        "service_categories",
        type_="foreignkey",
    )

    op.drop_index(
        "ix_service_categories_parent_category_id",
        table_name="service_categories",
    )

    op.drop_column(
        "service_categories",
        "is_system_seeded",
    )

    op.drop_column(
        "service_categories",
        "parent_category_id",
    )