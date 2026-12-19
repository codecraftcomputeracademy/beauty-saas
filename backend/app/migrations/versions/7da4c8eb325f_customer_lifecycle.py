"""Customer identity, explicit consent and protected duplicate resolution."""
from alembic import op
import sqlalchemy as sa

revision="7da4c8eb325f"
down_revision="6c93f7da214e"
branch_labels=None
depends_on=None


def upgrade():
    connection=op.get_bind()
    invalid=connection.execute(sa.text("""
        SELECT count(*) FROM customer_leads l JOIN customers c ON c.id=l.customer_id
        WHERE c.organization_id<>l.organization_id
    """)).scalar_one()
    if invalid:
        raise RuntimeError("Review cross-tenant lead/customer links before this migration; no identity repair is automatic")
    op.add_column("customers",sa.Column("merged_into_customer_id",sa.Uuid(),nullable=True))
    op.create_index("ix_customers_merged_into_customer_id","customers",["merged_into_customer_id"])
    op.create_foreign_key("fk_customer_merge_target","customers","customers",["merged_into_customer_id","organization_id"],["id","organization_id"])
    op.create_check_constraint("ck_customer_merge_inactive","customers","merged_into_customer_id IS NULL OR (merged_into_customer_id <> id AND status = 'INACTIVE')")
    for fk in sa.inspect(connection).get_foreign_keys("customer_leads"):
        if fk["constrained_columns"]==["customer_id"]:
            op.drop_constraint(fk["name"],"customer_leads",type_="foreignkey")
    op.create_foreign_key("fk_customer_leads_customer_org","customer_leads","customers",["customer_id","organization_id"],["id","organization_id"])
    op.create_table("customer_consent_events",
        sa.Column("id",sa.Uuid(),primary_key=True),
        sa.Column("organization_id",sa.Uuid(),nullable=False),
        sa.Column("customer_id",sa.Uuid(),nullable=False),
        sa.Column("contact_point_id",sa.Uuid(),nullable=False),
        sa.Column("purpose",sa.String(20),nullable=False),
        sa.Column("channel",sa.String(20),nullable=False),
        sa.Column("decision",sa.String(20),nullable=False),
        sa.Column("revision",sa.Integer(),nullable=False),
        sa.Column("evidence",sa.String(500),nullable=False),
        sa.Column("actor_user_id",sa.Uuid(),nullable=False),
        sa.Column("recorded_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.clock_timestamp()),
        sa.UniqueConstraint("organization_id","customer_id","contact_point_id","purpose","channel","revision",name="uq_customer_consent_revision"),
        sa.CheckConstraint("revision > 0",name="ck_customer_consent_revision"),
        sa.ForeignKeyConstraint(["customer_id","organization_id"],["customers.id","customers.organization_id"],name="fk_consent_customer_org"),
        sa.ForeignKeyConstraint(["contact_point_id","organization_id"],["contact_points.id","contact_points.organization_id"],name="fk_consent_contact_org"),
        sa.ForeignKeyConstraint(["actor_user_id","organization_id"],["users.id","users.organization_id"],name="fk_consent_actor_org"),
        sa.CheckConstraint("purpose IN ('APPOINTMENT','MARKETING') AND channel IN ('SMS','WHATSAPP','EMAIL','CALL') AND decision IN ('GRANTED','DENIED')",name="ck_consent_values"))
    op.create_index("ix_consent_customer_scope","customer_consent_events",
                    ["organization_id","customer_id","contact_point_id","purpose","channel","recorded_at"])
    op.execute("""
        CREATE FUNCTION guard_customer_merge_reference() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE target uuid; merged uuid;
        BEGIN
            target := (to_jsonb(NEW)->>TG_ARGV[0])::uuid;
            IF target IS NULL THEN RETURN NEW; END IF;
            SELECT merged_into_customer_id INTO merged FROM customers
              WHERE id=target AND organization_id=NEW.organization_id FOR KEY SHARE;
            IF NOT FOUND THEN RAISE EXCEPTION 'Customer unavailable in this organization' USING ERRCODE='23503'; END IF;
            IF merged IS NOT NULL THEN RAISE EXCEPTION 'Use the retained customer after merging' USING ERRCODE='23514'; END IF;
            RETURN NEW;
        END $$;
    """)
    for table,columns in (("appointments",["customer_id"]),("walk_in_queue_entries",["customer_id"]),
            ("invoices",["customer_id"]),("customer_deposit_transactions",["customer_id"]),
            ("customer_relationships",["customer_id","related_customer_id"]),("customer_leads",["customer_id"])):
        for column in columns:
            op.execute(f"""CREATE TRIGGER guard_{table}_{column} BEFORE INSERT OR UPDATE OF {column},organization_id ON {table}
                FOR EACH ROW EXECUTE FUNCTION guard_customer_merge_reference('{column}')""")
    op.execute("""
        CREATE FUNCTION guard_customer_merge() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.merged_into_customer_id IS NOT NULL AND NEW.merged_into_customer_id IS DISTINCT FROM OLD.merged_into_customer_id
            THEN RAISE EXCEPTION 'A retained merge cannot be rewritten' USING ERRCODE='23514'; END IF;
            IF NEW.merged_into_customer_id IS NOT NULL AND OLD.merged_into_customer_id IS NULL THEN
                IF EXISTS(SELECT 1 FROM customers WHERE merged_into_customer_id=NEW.id AND organization_id=NEW.organization_id)
                  OR EXISTS(SELECT 1 FROM appointments WHERE customer_id=NEW.id AND organization_id=NEW.organization_id)
                  OR EXISTS(SELECT 1 FROM walk_in_queue_entries WHERE customer_id=NEW.id AND organization_id=NEW.organization_id)
                  OR EXISTS(SELECT 1 FROM invoices WHERE customer_id=NEW.id AND organization_id=NEW.organization_id)
                  OR EXISTS(SELECT 1 FROM customer_deposit_transactions WHERE customer_id=NEW.id AND organization_id=NEW.organization_id)
                  OR EXISTS(SELECT 1 FROM customer_relationships WHERE (customer_id=NEW.id OR related_customer_id=NEW.id) AND organization_id=NEW.organization_id)
                THEN RAISE EXCEPTION 'Customer has history that must remain separate' USING ERRCODE='23514'; END IF;
                PERFORM 1 FROM customers WHERE id=NEW.merged_into_customer_id AND organization_id=NEW.organization_id
                  AND merged_into_customer_id IS NULL AND status='ACTIVE' FOR KEY SHARE;
                IF NOT FOUND THEN RAISE EXCEPTION 'Select an active retained customer' USING ERRCODE='23514'; END IF;
            END IF;
            RETURN NEW;
        END $$;
    """)
    op.execute("CREATE TRIGGER guard_customer_merge BEFORE UPDATE ON customers FOR EACH ROW EXECUTE FUNCTION guard_customer_merge()")
    op.execute("""
        CREATE FUNCTION protect_consent_history() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Consent history is append-only' USING ERRCODE='23514'; END $$;
    """)
    op.execute("""
        CREATE TRIGGER protect_consent_history BEFORE UPDATE OR DELETE ON customer_consent_events
            FOR EACH ROW EXECUTE FUNCTION protect_consent_history();
    """)
    op.execute("""
        INSERT INTO permissions(id,code,name,module,status) VALUES(gen_random_uuid(),'CUSTOMER_MERGE','Resolve unused duplicate customers','CUSTOMER','ACTIVE')
        ON CONFLICT(code) DO NOTHING;
    """)
    op.execute("""
        INSERT INTO roles(id,organization_id,code,name,role_type,status)
        VALUES(gen_random_uuid(),NULL,'PLATFORM_OWNER_CUSTOMER','Owner customer identity controls','SYSTEM','ACTIVE');
    """)
    op.execute("""
        INSERT INTO role_permissions(role_id,permission_id)
        SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
        WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_CUSTOMER' AND p.code='CUSTOMER_MERGE';
    """)
    op.execute("""
        INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),o.id,u.id,r.id,'ACTIVE' FROM organizations o
        JOIN users u ON u.id=o.administrator_user_id AND u.organization_id=o.id
        CROSS JOIN roles r WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_CUSTOMER';
    """)


def downgrade():
    raise RuntimeError("Customer identity and consent history require a forward fix or isolated pre-upgrade restore")
