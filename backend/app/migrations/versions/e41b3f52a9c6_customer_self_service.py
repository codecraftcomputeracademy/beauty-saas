"""Retained customer scheduling commands and governed online policies.

Revision ID: e41b3f52a9c6
Revises: d30a2e4198b5
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

revision = "e41b3f52a9c6"
down_revision = "d30a2e4198b5"
branch_labels = depends_on = None


def upgrade():
    op.create_table("customer_portal_commands",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("appointment_id", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("operation_key", pg.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("intent_hash", sa.String(64), nullable=False),
        sa.Column("result", pg.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["account_id","organization_id"], ["customer_portal_accounts.id","customer_portal_accounts.organization_id"], name="fk_portal_command_account"),
        sa.ForeignKeyConstraint(["appointment_id","organization_id"], ["appointments.id","appointments.organization_id"], name="fk_portal_command_appointment"),
        sa.UniqueConstraint("organization_id","account_id","operation_key", name="uq_portal_command_key"),
        sa.CheckConstraint("kind IN ('BOOK','RESCHEDULE','CANCEL')", name="ck_portal_command_kind"))
    op.add_column("appointment_events", sa.Column("created_by_customer_account_id", pg.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key("fk_appointment_event_customer_actor", "appointment_events", "customer_portal_accounts",
        ["created_by_customer_account_id","organization_id"], ["id","organization_id"])
    op.create_check_constraint("ck_appointment_event_actor", "appointment_events", "created_by_user_id IS NULL OR created_by_customer_account_id IS NULL")
    op.execute("""CREATE FUNCTION protect_portal_scheduling_evidence() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE actor_id uuid;
    BEGIN
        IF TG_OP <> 'INSERT' THEN
            IF TG_TABLE_NAME='customer_portal_commands' THEN
                RAISE EXCEPTION 'Customer scheduling evidence is immutable' USING ERRCODE='23514';
            END IF;
            IF OLD.created_by_customer_account_id IS NOT NULL THEN
                RAISE EXCEPTION 'Customer scheduling evidence is immutable' USING ERRCODE='23514';
            END IF;
            IF TG_OP='DELETE' THEN RETURN OLD; END IF;
        END IF;
        IF TG_TABLE_NAME='customer_portal_commands' THEN actor_id=NEW.account_id;
        ELSE actor_id=NEW.created_by_customer_account_id; END IF;
        IF actor_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM customer_portal_accounts a JOIN appointments v
            ON v.customer_id=a.customer_id AND v.organization_id=a.organization_id
            WHERE a.id=actor_id AND a.organization_id=NEW.organization_id AND v.id=NEW.appointment_id
        ) THEN RAISE EXCEPTION 'Customer must own the appointment' USING ERRCODE='23514'; END IF;
        RETURN NEW;
    END $$""")
    for table in ("customer_portal_commands", "appointment_events"):
        op.execute(f"CREATE TRIGGER protect_portal_scheduling_evidence BEFORE INSERT OR UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION protect_portal_scheduling_evidence()")
    op.execute("""INSERT INTO permissions(id,code,name,module,status)
        VALUES(gen_random_uuid(),'APPOINTMENT_POLICY_MANAGE','Manage appointment and customer booking policies','APPOINTMENTS','ACTIVE') ON CONFLICT(code) DO NOTHING""")
    op.execute("""INSERT INTO roles(id,organization_id,code,name,role_type,status)
        VALUES(gen_random_uuid(),NULL,'PLATFORM_OWNER_APPOINTMENT_POLICY','Owner appointment policy controls','SYSTEM','ACTIVE')""")
    op.execute("""INSERT INTO role_permissions(role_id,permission_id)
        SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
        WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_APPOINTMENT_POLICY' AND p.code='APPOINTMENT_POLICY_MANAGE'""")
    op.execute("""INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),o.id,u.id,r.id,'ACTIVE' FROM organizations o
        JOIN users u ON u.id=o.administrator_user_id AND u.organization_id=o.id CROSS JOIN roles r
        WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_APPOINTMENT_POLICY'""")


def downgrade():
    raise RuntimeError("Retain customer command evidence. Use a forward fix or isolated pre-upgrade restore.")
