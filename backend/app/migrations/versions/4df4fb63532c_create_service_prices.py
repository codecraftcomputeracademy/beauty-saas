"""create service prices

Revision ID: 4df4fb63532c
Revises: 97996075ac4e
Create Date: 2026-10-10 15:11:32.359321

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '4df4fb63532c'
down_revision: Union[str, Sequence[str], None] = '97996075ac4e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "service_prices",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "service_id",
            postgresql.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "branch_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "price",
            sa.Numeric(12, 2),
            nullable=False,
        ),
        sa.Column(
            "effective_from",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "effective_until",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_service_prices_organization_id",
        ),
        sa.ForeignKeyConstraint(
            ["service_id", "organization_id"],
            ["services.id", "services.organization_id"],
            name="fk_service_prices_service_same_org",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["branches.id"],
            name="fk_service_prices_branch_id",
        ),
        sa.CheckConstraint(
            "price >= 0",
            name="ck_service_prices_nonnegative_price",
        ),
        sa.CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from",
            name="ck_service_prices_valid_period",
        ),
    )

    op.create_index(
        "ix_service_prices_organization_id",
        "service_prices",
        ["organization_id"],
    )
    op.create_index(
        "ix_service_prices_service_id",
        "service_prices",
        ["service_id"],
    )
    op.create_index(
        "ix_service_prices_branch_id",
        "service_prices",
        ["branch_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_service_prices_branch_id", table_name="service_prices")
    op.drop_index("ix_service_prices_service_id", table_name="service_prices")
    op.drop_index(
        "ix_service_prices_organization_id",
        table_name="service_prices",
    )
    op.drop_table("service_prices")