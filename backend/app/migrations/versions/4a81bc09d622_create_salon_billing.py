"""create salon billing invoices, lines and payments"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "4a81bc09d622"
down_revision = "f6a7b8c9d012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("invoice_number", sa.String(40), nullable=False),
        sa.Column("currency_code", sa.String(3), nullable=False),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("paid_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("notes", sa.String(1000), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("subtotal >= 0 AND total_amount >= 0 AND paid_amount >= 0 AND paid_amount <= total_amount", name="ck_invoices_amounts"),
        sa.CheckConstraint("status IN ('UNPAID', 'PARTIALLY_PAID', 'PAID')", name="ck_invoices_status"),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_invoices_branch_org"),
        sa.ForeignKeyConstraint(["customer_id", "organization_id"], ["customers.id", "customers.organization_id"], name="fk_invoices_customer_org"),
        sa.ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_invoices_created_by_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "organization_id", name="uq_invoices_id_org"),
        sa.UniqueConstraint("id", "organization_id", "branch_id", name="uq_invoices_id_org_branch"),
        sa.UniqueConstraint("organization_id", "branch_id", "invoice_number", name="uq_invoices_branch_number"),
    )
    op.create_index("ix_invoices_organization_id", "invoices", ["organization_id"])
    op.create_index("ix_invoices_branch_id", "invoices", ["branch_id"])
    op.create_index("ix_invoices_customer_id", "invoices", ["customer_id"])
    op.create_index("ix_invoices_status", "invoices", ["status"])
    op.create_index("ix_invoices_created_at", "invoices", ["created_at"])

    op.create_table(
        "invoice_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_service_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("service_name", sa.String(150), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint("quantity > 0 AND unit_price >= 0 AND line_total >= 0", name="ck_invoice_lines_amounts"),
        sa.ForeignKeyConstraint(["invoice_id", "organization_id", "branch_id"], ["invoices.id", "invoices.organization_id", "invoices.branch_id"], name="fk_invoice_lines_invoice_org_branch", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["branch_service_id", "organization_id", "branch_id"], ["branch_services.id", "branch_services.organization_id", "branch_services.branch_id"], name="fk_invoice_lines_branch_service_org_branch"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_invoice_lines_organization_id", "invoice_lines", ["organization_id"])
    op.create_index("ix_invoice_lines_invoice_id", "invoice_lines", ["invoice_id"])
    op.create_index("ix_invoice_lines_branch_id", "invoice_lines", ["branch_id"])

    op.create_table(
        "invoice_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("method", sa.String(20), nullable=False),
        sa.Column("reference", sa.String(100), nullable=True),
        sa.Column("received_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_invoice_payments_amount"),
        sa.CheckConstraint("method IN ('CASH', 'CARD', 'UPI', 'BANK_TRANSFER', 'OTHER')", name="ck_invoice_payments_method"),
        sa.ForeignKeyConstraint(["invoice_id", "organization_id"], ["invoices.id", "invoices.organization_id"], name="fk_invoice_payments_invoice_org", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["received_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_invoice_payments_received_by_org"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_invoice_payments_organization_id", "invoice_payments", ["organization_id"])
    op.create_index("ix_invoice_payments_invoice_id", "invoice_payments", ["invoice_id"])


def downgrade() -> None:
    op.drop_table("invoice_payments")
    op.drop_table("invoice_lines")
    op.drop_table("invoices")
