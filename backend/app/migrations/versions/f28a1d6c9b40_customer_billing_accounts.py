"""add customer balance carry-forward and deposit ledger"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "f28a1d6c9b40"
down_revision = "e17c4a9b2d60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("invoices", sa.Column("balance_carried_amount", sa.Numeric(12, 2), nullable=False, server_default="0"))
    op.add_column("invoices", sa.Column("transferred_amount", sa.Numeric(12, 2), nullable=False, server_default="0"))
    op.drop_constraint("ck_invoices_amounts", "invoices", type_="check")
    op.create_check_constraint("ck_invoices_amounts", "invoices", "subtotal >= 0 AND discount_amount >= 0 AND tax_amount >= 0 AND balance_carried_amount >= 0 AND transferred_amount >= 0 AND total_amount >= 0 AND paid_amount >= 0 AND paid_amount + transferred_amount <= total_amount")
    op.drop_constraint("ck_invoices_status", "invoices", type_="check")
    op.create_check_constraint("ck_invoices_status", "invoices", "status IN ('UNPAID', 'PARTIALLY_PAID', 'PAID', 'SETTLED')")
    op.drop_constraint("ck_invoice_payments_method", "invoice_payments", type_="check")
    op.create_check_constraint("ck_invoice_payments_method", "invoice_payments", "method IN ('CASH', 'CARD', 'UPI', 'BANK_TRANSFER', 'OTHER', 'DEPOSIT')")

    op.create_table(
        "invoice_balance_transfers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("target_invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["source_invoice_id", "organization_id", "branch_id"], ["invoices.id", "invoices.organization_id", "invoices.branch_id"], name="fk_invoice_balance_transfers_source"),
        sa.ForeignKeyConstraint(["target_invoice_id", "organization_id", "branch_id"], ["invoices.id", "invoices.organization_id", "invoices.branch_id"], name="fk_invoice_balance_transfers_target"),
        sa.ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_invoice_balance_transfers_user"),
        sa.CheckConstraint("amount > 0", name="ck_invoice_balance_transfers_amount"),
        sa.UniqueConstraint("organization_id", "source_invoice_id", "target_invoice_id", name="uq_invoice_balance_transfers_pair"),
    )
    for column in ("organization_id", "branch_id", "source_invoice_id", "target_invoice_id"):
        op.create_index(f"ix_invoice_balance_transfers_{column}", "invoice_balance_transfers", [column])

    op.create_table(
        "customer_deposit_transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("transaction_type", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("reason", sa.String(250), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["customer_id", "organization_id"], ["customers.id", "customers.organization_id"], name="fk_customer_deposit_transactions_customer"),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_customer_deposit_transactions_branch"),
        sa.ForeignKeyConstraint(["invoice_id", "organization_id"], ["invoices.id", "invoices.organization_id"], name="fk_customer_deposit_transactions_invoice"),
        sa.ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_customer_deposit_transactions_user"),
        sa.CheckConstraint("amount <> 0", name="ck_customer_deposit_transactions_amount"),
        sa.CheckConstraint("transaction_type IN ('ADJUSTMENT', 'APPLY')", name="ck_customer_deposit_transactions_type"),
    )
    for column in ("organization_id", "branch_id", "customer_id", "invoice_id"):
        op.create_index(f"ix_customer_deposit_transactions_{column}", "customer_deposit_transactions", [column])


def downgrade() -> None:
    for column in ("organization_id", "branch_id", "customer_id", "invoice_id"):
        op.drop_index(f"ix_customer_deposit_transactions_{column}", table_name="customer_deposit_transactions")
    op.drop_table("customer_deposit_transactions")
    for column in ("organization_id", "branch_id", "source_invoice_id", "target_invoice_id"):
        op.drop_index(f"ix_invoice_balance_transfers_{column}", table_name="invoice_balance_transfers")
    op.drop_table("invoice_balance_transfers")
    op.drop_constraint("ck_invoice_payments_method", "invoice_payments", type_="check")
    op.create_check_constraint("ck_invoice_payments_method", "invoice_payments", "method IN ('CASH', 'CARD', 'UPI', 'BANK_TRANSFER', 'OTHER')")
    op.drop_constraint("ck_invoices_status", "invoices", type_="check")
    op.create_check_constraint("ck_invoices_status", "invoices", "status IN ('UNPAID', 'PARTIALLY_PAID', 'PAID')")
    op.drop_constraint("ck_invoices_amounts", "invoices", type_="check")
    op.create_check_constraint("ck_invoices_amounts", "invoices", "subtotal >= 0 AND discount_amount >= 0 AND tax_amount >= 0 AND total_amount >= 0 AND paid_amount >= 0 AND paid_amount <= total_amount")
    op.drop_column("invoices", "transferred_amount")
    op.drop_column("invoices", "balance_carried_amount")
