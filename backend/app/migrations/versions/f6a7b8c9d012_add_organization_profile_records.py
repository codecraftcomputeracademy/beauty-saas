"""add organisation registrations, contacts, addresses and bank accounts"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
revision = "f6a7b8c9d012"
down_revision = "e4b82d6f1a30"
branch_labels = None
depends_on = None

def upgrade():
    for table, cols in [
        ("organization_registrations", [sa.Column("registration_type", sa.String(40), nullable=False), sa.Column("registration_number", sa.String(100), nullable=False), sa.Column("issuing_authority", sa.String(200)), sa.Column("issued_on", sa.Date()), sa.Column("expires_on", sa.Date()), sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE"), sa.Column("notes", sa.Text())]),
        ("organization_contacts", [sa.Column("contact_type", sa.String(30), nullable=False, server_default="GENERAL"), sa.Column("name", sa.String(200), nullable=False), sa.Column("designation", sa.String(150)), sa.Column("email", sa.String(320)), sa.Column("phone", sa.String(30)), sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()), sa.Column("notes", sa.Text())]),
        ("organization_addresses", [sa.Column("address_type", sa.String(30), nullable=False), sa.Column("label", sa.String(100)), sa.Column("address_line_1", sa.String(250), nullable=False), sa.Column("address_line_2", sa.String(250)), sa.Column("landmark", sa.String(200)), sa.Column("city", sa.String(100), nullable=False), sa.Column("state", sa.String(100), nullable=False), sa.Column("postal_code", sa.String(20), nullable=False), sa.Column("country_code", sa.String(2), nullable=False, server_default="IN"), sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false())]),
        ("organization_bank_accounts", [sa.Column("bank_name", sa.String(150), nullable=False), sa.Column("account_holder_name", sa.String(200), nullable=False), sa.Column("account_number", sa.String(100), nullable=False), sa.Column("ifsc_code", sa.String(20), nullable=False), sa.Column("branch_name", sa.String(150)), sa.Column("account_type", sa.String(30), nullable=False, server_default="CURRENT"), sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()), sa.Column("status", sa.String(20), nullable=False, server_default="ACTIVE")]),
    ]:
        op.create_table(table, sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False), *cols, sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
        op.create_index(f"ix_{table}_organization_id", table, ["organization_id"])

def downgrade():
    for table in ("organization_bank_accounts", "organization_addresses", "organization_contacts", "organization_registrations"):
        op.drop_index(f"ix_{table}_organization_id", table_name=table)
        op.drop_table(table)
