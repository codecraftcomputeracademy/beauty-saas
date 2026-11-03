"""add customer leads"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = "4c7f2a9d1e30"
down_revision = "7ee5b1333234"
branch_labels = None
depends_on = None
def upgrade():
    op.create_table("customer_leads",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("lead_code", sa.String(50), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("phone", sa.String(40)), sa.Column("email", sa.String(255)),
        sa.Column("source", sa.String(80)), sa.Column("service_interest", sa.String(200)),
        sa.Column("status", sa.String(30), nullable=False), sa.Column("follow_up_date", sa.Date()),
        sa.Column("notes", sa.Text()), sa.Column("customer_id", postgresql.UUID(as_uuid=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"]), sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "organization_id", name="uq_customer_leads_id_organization"),
        sa.UniqueConstraint("organization_id", "lead_code", name="uq_customer_leads_org_code"))
    op.create_index("ix_customer_leads_organization_id", "customer_leads", ["organization_id"])
    op.create_index("ix_customer_leads_status", "customer_leads", ["organization_id", "status"])
def downgrade():
    op.drop_index("ix_customer_leads_status", table_name="customer_leads")
    op.drop_index("ix_customer_leads_organization_id", table_name="customer_leads")
    op.drop_table("customer_leads")
