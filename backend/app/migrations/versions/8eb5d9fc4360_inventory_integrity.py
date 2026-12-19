"""Reviewed stock counts, immutable evidence and atomic inventory commands."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "8eb5d9fc4360"
down_revision = "7da4c8eb325f"
branch_labels = None
depends_on = None
EVIDENCE = (
    "inventory_movements", "inventory_counts", "inventory_count_sessions", "inventory_transfers",
    "inventory_goods_receipts", "inventory_goods_receipt_lines", "inventory_supplier_returns",
    "inventory_supplier_return_lines", "inventory_commands",
)


def upgrade():
    connection = op.get_bind()
    # Abort before DDL; never manufacture a historical opening movement.
    drift = connection.execute(sa.text("""
        SELECT count(*) FROM branch_product_balances b FULL JOIN (
            SELECT organization_id, branch_id, product_id, sum(quantity_delta) AS quantity
            FROM inventory_movements GROUP BY organization_id, branch_id, product_id
        ) m USING (organization_id, branch_id, product_id)
        WHERE coalesce(b.quantity_on_hand, 0) <> coalesce(m.quantity, 0)
    """)).scalar_one()
    if drift:
        raise RuntimeError(f"Stock ledger/balance mismatch in {drift} scopes. Investigate legacy stock before Phase 6; no automatic repair.")
    op.add_column("branch_product_balances", sa.Column("revision", sa.BigInteger(), nullable=False, server_default="0"))
    op.create_index("ix_inventory_movements_scope", "inventory_movements", ["organization_id", "branch_id", "product_id"])
    op.add_column("inventory_purchase_orders", sa.Column("close_reason", sa.String(250), nullable=True))
    op.drop_constraint("ck_inventory_purchase_orders_status", "inventory_purchase_orders", type_="check")
    op.create_check_constraint("ck_inventory_purchase_orders_status", "inventory_purchase_orders",
        "status IN ('ORDERED', 'PARTIALLY_RECEIVED', 'RECEIVED', 'CANCELLED', 'CLOSED')")
    op.create_table("inventory_commands",
        sa.Column("organization_id", sa.Uuid(), primary_key=True),
        sa.Column("idempotency_key", sa.Uuid(), primary_key=True),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("destination_branch_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("command_type", sa.String(40), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("response", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["branch_id","organization_id"], ["branches.id","branches.organization_id"], name="fk_inventory_commands_branch"),
        sa.ForeignKeyConstraint(["destination_branch_id","organization_id"], ["branches.id","branches.organization_id"], name="fk_inventory_commands_destination"),
        sa.ForeignKeyConstraint(["actor_user_id","organization_id"], ["users.id","users.organization_id"], name="fk_inventory_commands_actor"),
    )
    op.execute("""
        CREATE FUNCTION inventory_balance_revision() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF ROW(NEW.organization_id, NEW.branch_id, NEW.product_id) IS DISTINCT FROM
               ROW(OLD.organization_id, OLD.branch_id, OLD.product_id) THEN
                RAISE EXCEPTION 'Stock balance identity cannot change';
            END IF;
            NEW.revision := OLD.revision + CASE WHEN NEW.quantity_on_hand IS DISTINCT FROM OLD.quantity_on_hand THEN 1 ELSE 0 END;
            IF NEW.revision <> OLD.revision THEN NEW.updated_at := clock_timestamp(); END IF;
            RETURN NEW;
        END $$;
    """)
    op.execute("""
        CREATE TRIGGER inventory_balance_revision BEFORE UPDATE ON branch_product_balances
        FOR EACH ROW EXECUTE FUNCTION inventory_balance_revision();
    """)
    op.execute("""
        CREATE FUNCTION inventory_evidence_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Posted inventory evidence is immutable; record a correction'; END $$;
    """)
    for table in EVIDENCE:
        op.execute(f"CREATE TRIGGER inventory_evidence_immutable BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION inventory_evidence_immutable()")
    op.execute("CREATE TRIGGER inventory_balance_retained BEFORE DELETE ON branch_product_balances FOR EACH ROW EXECUTE FUNCTION inventory_evidence_immutable()")


def downgrade():
    raise RuntimeError("Inventory evidence must be retained. Use a reviewed forward fix or restore an isolated pre-upgrade backup.")
