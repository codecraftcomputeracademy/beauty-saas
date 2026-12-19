"""Append-only financial corrections and branch reconciliation."""
from alembic import op
import sqlalchemy as sa

revision = "6c93f7da214e"
down_revision = "5b82e6cf103d"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("invoices",sa.Column("credited_amount",sa.Numeric(12,2),nullable=False,server_default="0"))
    op.add_column("invoices",sa.Column("credited_tax_amount",sa.Numeric(12,2),nullable=False,server_default="0"))
    op.drop_constraint("ck_invoices_amounts","invoices",type_="check")
    op.create_check_constraint("ck_invoices_amounts","invoices",'subtotal >= 0 AND discount_amount >= 0 AND tax_amount >= 0 AND balance_carried_amount >= 0 AND transferred_amount >= 0 AND total_amount >= 0 AND paid_amount >= 0 AND credited_amount >= 0 AND credited_tax_amount >= 0 AND credited_tax_amount <= tax_amount AND credited_amount <= total_amount - balance_carried_amount AND paid_amount + transferred_amount + credited_amount <= total_amount')
    op.drop_constraint("ck_invoices_status","invoices",type_="check")
    op.create_check_constraint("ck_invoices_status","invoices","status IN ('UNPAID', 'PARTIALLY_PAID', 'PAID', 'SETTLED', 'CREDITED', 'VOID')")
    op.create_unique_constraint("uq_invoice_payments_scope","invoice_payments",["id","organization_id","invoice_id"])
    op.create_unique_constraint("uq_customer_deposit_transactions_scope","customer_deposit_transactions",["id","organization_id"])
    op.add_column("customer_deposit_transactions",sa.Column("source_transaction_id",sa.Uuid(),nullable=True))
    op.create_foreign_key("fk_customer_deposit_source","customer_deposit_transactions","customer_deposit_transactions",["source_transaction_id","organization_id"],["id","organization_id"])
    op.drop_constraint("ck_customer_deposit_transactions_type","customer_deposit_transactions",type_="check")
    op.create_check_constraint('ck_customer_deposit_transactions_type',"customer_deposit_transactions","transaction_type IN ('ADJUSTMENT', 'APPLY', 'RECEIPT', 'RESTORE', 'REFUND')")
    op.create_check_constraint('ck_customer_deposit_refund',"customer_deposit_transactions","transaction_type != 'REFUND' OR (amount < 0 AND source_transaction_id IS NOT NULL AND method IS NOT NULL AND currency_code IS NOT NULL)")
    op.create_check_constraint('ck_customer_deposit_restore',"customer_deposit_transactions","transaction_type != 'RESTORE' OR (amount > 0 AND invoice_id IS NOT NULL)")
    op.execute("\nCREATE TABLE invoice_credits (\n\tid UUID NOT NULL, \n\torganization_id UUID NOT NULL, \n\tbranch_id UUID NOT NULL, \n\tinvoice_id UUID NOT NULL, \n\tkind VARCHAR(10) NOT NULL, \n\tamount NUMERIC(12, 2) NOT NULL, \n\ttax_amount NUMERIC(12, 2) NOT NULL, \n\tcurrency_code VARCHAR(3) NOT NULL, \n\treason VARCHAR(250) NOT NULL, \n\tstock_returned BOOLEAN NOT NULL, \n\tactor_user_id UUID NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT fk_invoice_credits_invoice FOREIGN KEY(invoice_id, organization_id, branch_id) REFERENCES invoices (id, organization_id, branch_id), \n\tCONSTRAINT fk_invoice_credits_actor FOREIGN KEY(actor_user_id, organization_id) REFERENCES users (id, organization_id), \n\tCONSTRAINT uq_invoice_credits_scope UNIQUE (id, organization_id, invoice_id), \n\tCONSTRAINT ck_invoice_credits_amount CHECK (amount > 0 AND tax_amount >= 0 AND tax_amount <= amount), \n\tCONSTRAINT ck_invoice_credits_kind CHECK (kind IN ('CREDIT','VOID'))\n)\n\n")
    op.execute('CREATE INDEX ix_invoice_credits_branch_id ON invoice_credits (branch_id)')
    op.execute('CREATE INDEX ix_invoice_credits_invoice_id ON invoice_credits (invoice_id)')
    op.execute('CREATE INDEX ix_invoice_credits_organization_id ON invoice_credits (organization_id)')
    op.execute("\nCREATE TABLE payment_returns (\n\tid UUID NOT NULL, \n\torganization_id UUID NOT NULL, \n\tbranch_id UUID NOT NULL, \n\tinvoice_id UUID NOT NULL, \n\tpayment_id UUID NOT NULL, \n\tcredit_id UUID, \n\tamount NUMERIC(12, 2) NOT NULL, \n\tcurrency_code VARCHAR(3) NOT NULL, \n\tmethod VARCHAR(20) NOT NULL, \n\treference VARCHAR(100), \n\treason VARCHAR(250) NOT NULL, \n\tactor_user_id UUID NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tPRIMARY KEY (id), \n\tCONSTRAINT fk_payment_returns_payment FOREIGN KEY(payment_id, organization_id, invoice_id) REFERENCES invoice_payments (id, organization_id, invoice_id), \n\tCONSTRAINT fk_payment_returns_invoice FOREIGN KEY(invoice_id, organization_id, branch_id) REFERENCES invoices (id, organization_id, branch_id), \n\tCONSTRAINT fk_payment_returns_credit FOREIGN KEY(credit_id, organization_id, invoice_id) REFERENCES invoice_credits (id, organization_id, invoice_id), \n\tCONSTRAINT fk_payment_returns_actor FOREIGN KEY(actor_user_id, organization_id) REFERENCES users (id, organization_id), \n\tCONSTRAINT ck_payment_returns_amount CHECK (amount > 0), \n\tCONSTRAINT ck_payment_returns_method CHECK (method IN ('CASH','CARD','UPI','BANK_TRANSFER','OTHER','DEPOSIT'))\n)\n\n")
    op.execute('CREATE INDEX ix_payment_returns_branch_id ON payment_returns (branch_id)')
    op.execute('CREATE INDEX ix_payment_returns_invoice_id ON payment_returns (invoice_id)')
    op.execute('CREATE INDEX ix_payment_returns_organization_id ON payment_returns (organization_id)')
    op.execute('CREATE INDEX ix_payment_returns_payment_id ON payment_returns (payment_id)')
    op.execute('\nCREATE TABLE branch_billing_settings (\n\torganization_id UUID NOT NULL, \n\tbranch_id UUID NOT NULL, \n\tdefault_tax_rate_percent NUMERIC(5, 2) NOT NULL, \n\tallow_credit_sales BOOLEAN NOT NULL, \n\tPRIMARY KEY (organization_id, branch_id), \n\tCONSTRAINT fk_billing_settings_branch FOREIGN KEY(branch_id, organization_id) REFERENCES branches (id, organization_id), \n\tCONSTRAINT ck_billing_settings_tax CHECK (default_tax_rate_percent >= 0 AND default_tax_rate_percent <= 100)\n)\n\n')
    op.execute('\nCREATE TABLE billing_day_closes (\n\tid UUID NOT NULL, \n\torganization_id UUID NOT NULL, \n\tbranch_id UUID NOT NULL, \n\tbusiness_date DATE NOT NULL, \n\trevision INTEGER NOT NULL, \n\tcurrency_code VARCHAR(3) NOT NULL, \n\topening_float NUMERIC(12, 2) NOT NULL, \n\tsnapshot JSONB NOT NULL, \n\tcounted JSONB NOT NULL, \n\tvariance JSONB NOT NULL, \n\treason VARCHAR(250), \n\tclosed_by_user_id UUID NOT NULL, \n\tclosed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\treopened_at TIMESTAMP WITH TIME ZONE, \n\treopened_by_user_id UUID, \n\treopen_reason VARCHAR(250), \n\tPRIMARY KEY (id), \n\tCONSTRAINT fk_billing_day_closes_branch FOREIGN KEY(branch_id, organization_id) REFERENCES branches (id, organization_id), \n\tCONSTRAINT fk_billing_day_closes_actor FOREIGN KEY(closed_by_user_id, organization_id) REFERENCES users (id, organization_id), \n\tCONSTRAINT fk_billing_day_closes_reopened FOREIGN KEY(reopened_by_user_id, organization_id) REFERENCES users (id, organization_id), \n\tCONSTRAINT uq_billing_day_close_revision UNIQUE (organization_id, branch_id, business_date, revision), \n\tCONSTRAINT ck_billing_day_close_values CHECK (opening_float >= 0 AND revision > 0)\n)\n\n')
    op.execute('CREATE UNIQUE INDEX uq_billing_day_close_active ON billing_day_closes (organization_id, branch_id, business_date) WHERE reopened_at IS NULL')
    op.execute("""
        CREATE OR REPLACE FUNCTION protect_branch_financial_currency() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF (OLD.currency_code IS DISTINCT FROM NEW.currency_code OR OLD.timezone IS DISTINCT FROM NEW.timezone)
               AND (EXISTS (SELECT 1 FROM invoices WHERE branch_id=OLD.id AND organization_id=OLD.organization_id)
                 OR EXISTS (SELECT 1 FROM customer_deposit_transactions WHERE branch_id=OLD.id AND organization_id=OLD.organization_id)
                 OR EXISTS (SELECT 1 FROM billing_day_closes WHERE branch_id=OLD.id AND organization_id=OLD.organization_id))
            THEN RAISE EXCEPTION 'Branch currency and timezone cannot change after financial activity' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
    """)
    connection=op.get_bind()
    for code,name in (("BILLING_REFUND","Credit bills and refund payments"),("BILLING_CLOSE","Close and reopen branch billing days"),("BILLING_POLICY_MANAGE","Manage branch billing policies")):
        connection.execute(sa.text("""
            INSERT INTO permissions(id,code,name,module,status)
            VALUES(gen_random_uuid(),:code,:name,'BILLING','ACTIVE') ON CONFLICT(code) DO NOTHING
        """),{"code":code,"name":name})
        connection.execute(sa.text("""
            INSERT INTO role_permissions(role_id,permission_id)
            SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
            WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_FINANCE' AND p.code=:code
            ON CONFLICT DO NOTHING
        """),{"code":code})


def downgrade():
    raise RuntimeError("Financial history requires a forward fix or an isolated pre-upgrade restore.")
