"""link salon invoices to completed appointments"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "c8f3a91d2b60"
down_revision = "b8c4d2a7f610"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("invoices", sa.Column("appointment_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_invoices_appointment_org", "invoices", "appointments",
        ["appointment_id", "organization_id"], ["id", "organization_id"],
    )
    op.create_unique_constraint("uq_invoices_appointment", "invoices", ["organization_id", "appointment_id"])
    op.create_index("ix_invoices_appointment_id", "invoices", ["appointment_id"])

    op.add_column("invoice_lines", sa.Column("appointment_service_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_invoice_lines_appointment_service_org", "invoice_lines", "appointment_services",
        ["appointment_service_id", "organization_id"], ["id", "organization_id"],
    )
    op.create_unique_constraint("uq_invoice_lines_appointment_service", "invoice_lines", ["organization_id", "appointment_service_id"])
    op.create_index("ix_invoice_lines_appointment_service_id", "invoice_lines", ["appointment_service_id"])


def downgrade() -> None:
    op.drop_index("ix_invoice_lines_appointment_service_id", table_name="invoice_lines")
    op.drop_constraint("uq_invoice_lines_appointment_service", "invoice_lines", type_="unique")
    op.drop_constraint("fk_invoice_lines_appointment_service_org", "invoice_lines", type_="foreignkey")
    op.drop_column("invoice_lines", "appointment_service_id")
    op.drop_index("ix_invoices_appointment_id", table_name="invoices")
    op.drop_constraint("uq_invoices_appointment", "invoices", type_="unique")
    op.drop_constraint("fk_invoices_appointment_org", "invoices", type_="foreignkey")
    op.drop_column("invoices", "appointment_id")
