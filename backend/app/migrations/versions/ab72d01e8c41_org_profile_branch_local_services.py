"""organization profile support and branch-local catalog services

Revision ID: ab72d01e8c41
Revises: f1a2b3c4d5e6
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "ab72d01e8c41"
down_revision: Union[str, Sequence[str], None] = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("services", sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_index("ix_services_branch_id", "services", ["branch_id"], unique=False)
    op.create_foreign_key(
        "fk_services_branch_same_org", "services", "branches",
        ["branch_id", "organization_id"], ["id", "organization_id"],
    )
    op.drop_constraint("uq_services_organization_code", "services", type_="unique")
    op.drop_constraint("uq_services_organization_name", "services", type_="unique")
    op.create_index(
        "uq_services_global_organization_code", "services", ["organization_id", "code"],
        unique=True, postgresql_where=sa.text("branch_id IS NULL"),
    )
    op.create_index(
        "uq_services_global_organization_name", "services", ["organization_id", "name"],
        unique=True, postgresql_where=sa.text("branch_id IS NULL"),
    )
    op.create_index(
        "uq_services_branch_code", "services", ["organization_id", "branch_id", "code"],
        unique=True, postgresql_where=sa.text("branch_id IS NOT NULL"),
    )
    op.create_index(
        "uq_services_branch_name", "services", ["organization_id", "branch_id", "name"],
        unique=True, postgresql_where=sa.text("branch_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_services_branch_name", table_name="services")
    op.drop_index("uq_services_branch_code", table_name="services")
    op.drop_index("uq_services_global_organization_name", table_name="services")
    op.drop_index("uq_services_global_organization_code", table_name="services")
    op.create_unique_constraint("uq_services_organization_name", "services", ["organization_id", "name"])
    op.create_unique_constraint("uq_services_organization_code", "services", ["organization_id", "code"])
    op.drop_constraint("fk_services_branch_same_org", "services", type_="foreignkey")
    op.drop_index("ix_services_branch_id", table_name="services")
    op.drop_column("services", "branch_id")
