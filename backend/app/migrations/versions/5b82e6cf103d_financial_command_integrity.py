"""Durable financial command results, tender-backed deposits and isolated finance authority."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "5b82e6cf103d"
down_revision = "3a71d4be920c"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("financial_commands",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("idempotency_key", sa.Uuid(), primary_key=True),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("command_type", sa.String(40), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("response", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["branch_id","organization_id"], ["branches.id","branches.organization_id"], name="fk_financial_commands_branch"),
        sa.ForeignKeyConstraint(["actor_user_id","organization_id"], ["users.id","users.organization_id"], name="fk_financial_commands_actor"))
    # Historical names cannot be reconstructed reliably. Null means current-profile fallback.
    op.add_column("invoices", sa.Column("customer_name_snapshot", sa.String(300), nullable=True))
    for name, length in (("currency_code",3),("method",20),("reference",100)):
        op.add_column("customer_deposit_transactions", sa.Column(name, sa.String(length), nullable=True))
    # Preserve old adjustments without fabricating tender or currency evidence.
    op.drop_constraint("ck_customer_deposit_transactions_type", "customer_deposit_transactions", type_="check")
    op.create_check_constraint("ck_customer_deposit_transactions_type", "customer_deposit_transactions", "transaction_type IN ('ADJUSTMENT', 'APPLY', 'RECEIPT')")
    op.create_check_constraint("ck_customer_deposit_receipt", "customer_deposit_transactions", "transaction_type != 'RECEIPT' OR (amount > 0 AND method IN ('CASH', 'CARD', 'UPI', 'BANK_TRANSFER', 'OTHER') AND method IS NOT NULL AND currency_code IS NOT NULL)")
    op.create_check_constraint("ck_customer_deposit_application", "customer_deposit_transactions", "transaction_type != 'APPLY' OR (amount < 0 AND invoice_id IS NOT NULL)")
    op.execute("""
        CREATE FUNCTION protect_branch_financial_currency() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.currency_code IS DISTINCT FROM NEW.currency_code AND
               (EXISTS (SELECT 1 FROM invoices WHERE branch_id=OLD.id AND organization_id=OLD.organization_id)
                OR EXISTS (SELECT 1 FROM customer_deposit_transactions WHERE branch_id=OLD.id AND organization_id=OLD.organization_id))
            THEN RAISE EXCEPTION 'Branch currency cannot change after financial entries exist' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
    """)
    op.execute("""
        CREATE TRIGGER protect_branch_financial_currency BEFORE UPDATE ON branches
        FOR EACH ROW EXECUTE FUNCTION protect_branch_financial_currency()
    """)
    permissions = {'BILLING_PRICE_OVERRIDE': 'Override billing prices', 'BILLING_DISCOUNT': 'Apply billing discounts', 'BILLING_TAX_OVERRIDE': 'Override billing tax', 'BILLING_DEPOSIT_CORRECT': 'Correct customer deposit balances'}
    connection = op.get_bind()
    for code, name in permissions.items():
        connection.execute(sa.text("""
            INSERT INTO permissions (id, code, name, module, status)
            VALUES (gen_random_uuid(), :code, :name, 'BILLING', 'ACTIVE')
            ON CONFLICT (code) DO NOTHING
        """), {"code":code, "name":name})
    op.execute("""
        INSERT INTO roles (id, organization_id, code, name, role_type, status)
        VALUES (gen_random_uuid(), NULL, 'PLATFORM_OWNER_FINANCE', 'Owner finance controls', 'SYSTEM', 'ACTIVE')
    """)
    for code in permissions:
        connection.execute(sa.text("""
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
            WHERE r.organization_id IS NULL AND r.code = 'PLATFORM_OWNER_FINANCE' AND p.code = :code
        """), {"code":code})
    op.execute("""
        INSERT INTO role_assignments (id, organization_id, user_id, role_id, status)
        SELECT gen_random_uuid(), o.id, u.id, r.id, 'ACTIVE'
        FROM organizations o JOIN users u ON u.id=o.administrator_user_id AND u.organization_id=o.id
        CROSS JOIN roles r WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_FINANCE'
    """)


def downgrade():
    raise RuntimeError("Financial history requires a forward fix or an isolated pre-upgrade restore.")
