"""persist invoice discounts, taxes, and POS line details"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "e17c4a9b2d60"
down_revision = "d9e4a6b7c812"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("""
        INSERT INTO permissions (id, code, name, description, module, status)
        VALUES
          (gen_random_uuid(), 'CUSTOMER_RELATIONSHIP_VIEW', 'View Customer Relationships', 'Allows viewing customer relationship records and types', 'CUSTOMER', 'ACTIVE'),
          (gen_random_uuid(), 'CUSTOMER_RELATIONSHIP_MANAGE', 'Manage Customer Relationships', 'Allows creating and updating customer relationship records and types', 'CUSTOMER', 'ACTIVE')
        ON CONFLICT (code) DO UPDATE SET name = EXCLUDED.name, description = EXCLUDED.description,
          module = EXCLUDED.module, status = 'ACTIVE', updated_at = now()
    """))
    op.add_column("invoices", sa.Column("discount_type", sa.String(10), nullable=False, server_default="NONE"))
    op.add_column("invoices", sa.Column("discount_value", sa.Numeric(12, 2), nullable=False, server_default="0"))
    op.add_column("invoices", sa.Column("discount_amount", sa.Numeric(12, 2), nullable=False, server_default="0"))
    op.add_column("invoices", sa.Column("tax_rate_percent", sa.Numeric(5, 2), nullable=False, server_default="0"))
    op.add_column("invoices", sa.Column("tax_amount", sa.Numeric(12, 2), nullable=False, server_default="0"))
    op.add_column("invoice_lines", sa.Column("discount_type", sa.String(10), nullable=False, server_default="NONE"))
    op.add_column("invoice_lines", sa.Column("discount_value", sa.Numeric(12, 2), nullable=False, server_default="0"))
    op.add_column("invoice_lines", sa.Column("discount_amount", sa.Numeric(12, 2), nullable=False, server_default="0"))
    op.add_column("invoice_lines", sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("invoice_lines", sa.Column("notes", sa.String(500), nullable=True))
    op.create_foreign_key("fk_invoice_lines_employee_org", "invoice_lines", "employees", ["employee_id", "organization_id"], ["id", "organization_id"])
    op.create_index("ix_invoice_lines_employee_id", "invoice_lines", ["employee_id"])
    op.drop_constraint("ck_invoices_amounts", "invoices", type_="check")
    op.create_check_constraint("ck_invoices_amounts", "invoices", "subtotal >= 0 AND discount_amount >= 0 AND tax_amount >= 0 AND total_amount >= 0 AND paid_amount >= 0 AND paid_amount <= total_amount")
    op.create_check_constraint("ck_invoices_discount_type", "invoices", "discount_type IN ('NONE', 'FIXED', 'PERCENT') AND discount_value >= 0 AND tax_rate_percent >= 0 AND tax_rate_percent <= 100")
    op.drop_constraint("ck_invoice_lines_amounts", "invoice_lines", type_="check")
    op.create_check_constraint("ck_invoice_lines_amounts", "invoice_lines", "quantity > 0 AND unit_price >= 0 AND discount_amount >= 0 AND line_total >= 0")
    op.create_check_constraint("ck_invoice_lines_discount_type", "invoice_lines", "discount_type IN ('NONE', 'FIXED', 'PERCENT') AND discount_value >= 0")


def downgrade() -> None:
    op.drop_constraint("ck_invoice_lines_discount_type", "invoice_lines", type_="check")
    op.drop_constraint("ck_invoices_discount_type", "invoices", type_="check")
    op.drop_constraint("ck_invoice_lines_amounts", "invoice_lines", type_="check")
    op.create_check_constraint("ck_invoice_lines_amounts", "invoice_lines", "quantity > 0 AND unit_price >= 0 AND line_total >= 0")
    op.drop_constraint("ck_invoices_amounts", "invoices", type_="check")
    op.create_check_constraint("ck_invoices_amounts", "invoices", "subtotal >= 0 AND total_amount >= 0 AND paid_amount >= 0 AND paid_amount <= total_amount")
    op.drop_index("ix_invoice_lines_employee_id", table_name="invoice_lines")
    op.drop_constraint("fk_invoice_lines_employee_org", "invoice_lines", type_="foreignkey")
    for column in ("notes", "employee_id", "discount_amount", "discount_value", "discount_type"):
        op.drop_column("invoice_lines", column)
    for column in ("tax_amount", "tax_rate_percent", "discount_amount", "discount_value", "discount_type"):
        op.drop_column("invoices", column)
