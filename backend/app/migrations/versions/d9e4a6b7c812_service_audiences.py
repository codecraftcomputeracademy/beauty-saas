"""add organization-scoped service audiences"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "d9e4a6b7c812"
down_revision = "c8f3a91d2b60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "service_audiences",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("is_system_seeded", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "code", name="uq_service_audiences_org_code"),
        sa.UniqueConstraint("id", "organization_id", name="uq_service_audiences_id_org"),
    )
    op.create_index("ix_service_audiences_organization_id", "service_audiences", ["organization_id"])

    op.execute("""
        INSERT INTO service_audiences (organization_id, code, name, description, status, is_system_seeded, sort_order)
        SELECT o.id, audience.code, audience.name, audience.description, 'ACTIVE', true, audience.sort_order
        FROM organizations o
        CROSS JOIN (VALUES
            ('MEN', 'Men', 'Services intended for men.', 10),
            ('WOMEN', 'Women', 'Services intended for women.', 20),
            ('UNISEX', 'Unisex', 'Services suitable for any customer.', 30)
        ) AS audience(code, name, description, sort_order)
        ON CONFLICT (organization_id, code) DO NOTHING
    """)

    op.add_column("services", sa.Column("service_audience_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.execute("""
        UPDATE services AS s
        SET service_audience_id = a.id
        FROM service_audiences AS a
        WHERE a.organization_id = s.organization_id AND a.code = 'UNISEX'
    """)
    op.alter_column("services", "service_audience_id", nullable=False)
    op.create_index("ix_services_service_audience_id", "services", ["service_audience_id"])
    op.create_foreign_key(
        "fk_services_audience_same_org", "services", "service_audiences",
        ["service_audience_id", "organization_id"], ["id", "organization_id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_services_audience_same_org", "services", type_="foreignkey")
    op.drop_index("ix_services_service_audience_id", table_name="services")
    op.drop_column("services", "service_audience_id")
    op.drop_index("ix_service_audiences_organization_id", table_name="service_audiences")
    op.drop_table("service_audiences")
