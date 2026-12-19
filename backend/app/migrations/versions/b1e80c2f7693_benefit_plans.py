"""Versioned membership/package plans; no fabricated customer entitlements."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b1e80c2f7693"
down_revision = "a0d7fb1e6582"
branch_labels = None
depends_on = None

def upgrade():
    uuid = postgresql.UUID(as_uuid=True)
    op.create_table("benefit_plans",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("organization_id", uuid, nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("created_by_user_id", uuid, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name="fk_benefit_plan_org"),
        sa.ForeignKeyConstraint(["created_by_user_id","organization_id"], ["users.id","users.organization_id"], name="fk_benefit_plan_actor"),
        sa.UniqueConstraint("id","organization_id",name="uq_benefit_plan_scope"),
        sa.UniqueConstraint("organization_id","code",name="uq_benefit_plan_code"),
        sa.CheckConstraint("kind IN ('MEMBERSHIP','PACKAGE')",name="ck_benefit_plan_kind"),
        sa.CheckConstraint("status IN ('ACTIVE','ARCHIVED') AND revision > 0",name="ck_benefit_plan_state"),
    )
    op.create_table("benefit_plan_versions",
        sa.Column("id",uuid,primary_key=True),
        sa.Column("organization_id",uuid,nullable=False),
        sa.Column("plan_id",uuid,nullable=False),
        sa.Column("revision",sa.Integer(),nullable=False),
        sa.Column("definition",postgresql.JSONB(),nullable=False),
        sa.Column("reason",sa.String(500),nullable=False),
        sa.Column("created_by_user_id",uuid,nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.ForeignKeyConstraint(["plan_id","organization_id"],["benefit_plans.id","benefit_plans.organization_id"],name="fk_benefit_version_plan"),
        sa.ForeignKeyConstraint(["created_by_user_id","organization_id"],["users.id","users.organization_id"],name="fk_benefit_version_actor"),
        sa.UniqueConstraint("id","organization_id",name="uq_benefit_version_scope"),
        sa.UniqueConstraint("organization_id","plan_id","revision",name="uq_benefit_version_revision"),
        sa.CheckConstraint("revision > 0 AND jsonb_typeof(definition) = 'object'",name="ck_benefit_version_definition"),
    )
    op.execute("""CREATE TRIGGER protect_benefit_plan_versions BEFORE UPDATE OR DELETE ON benefit_plan_versions
        FOR EACH ROW EXECUTE FUNCTION protect_membership_policy_history()""")
    op.execute("""CREATE FUNCTION protect_benefit_plan_identity() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Archive plans; retain published history' USING ERRCODE='23514';
            END IF;
            IF (NEW.id,NEW.organization_id,NEW.code,NEW.kind,NEW.created_by_user_id,NEW.created_at)
                IS DISTINCT FROM (OLD.id,OLD.organization_id,OLD.code,OLD.kind,OLD.created_by_user_id,OLD.created_at)
                OR NEW.revision <= OLD.revision THEN
                RAISE EXCEPTION 'Plan identity is immutable and revisions must advance' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$""")
    op.execute("""CREATE TRIGGER protect_benefit_plan_identity BEFORE UPDATE OR DELETE ON benefit_plans
        FOR EACH ROW EXECUTE FUNCTION protect_benefit_plan_identity()""")
    for code,name in (
        ("MEMBERSHIP_VIEW","View membership and package plans"),
        ("MEMBERSHIP_PLAN_MANAGE","Manage membership and package plans"),
    ):
        op.get_bind().execute(sa.text("""INSERT INTO permissions(id,code,name,module,status)
            VALUES(gen_random_uuid(),:code,:name,'MEMBERSHIP','ACTIVE') ON CONFLICT(code) DO NOTHING"""),
            {"code":code,"name":name})
    # A separate platform role avoids enriching an existing shared tenant role.
    op.execute("""INSERT INTO roles(id,organization_id,code,name,role_type,status)
        VALUES(gen_random_uuid(),NULL,'PLATFORM_OWNER_BENEFIT_PLANS','Owner benefit plan controls','SYSTEM','ACTIVE')""")
    op.execute("""INSERT INTO role_permissions(role_id,permission_id)
        SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
        WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_BENEFIT_PLANS'
        AND p.code IN ('MEMBERSHIP_VIEW','MEMBERSHIP_PLAN_MANAGE')""")
    op.execute("""INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),o.id,u.id,r.id,'ACTIVE' FROM organizations o
        JOIN users u ON u.id=o.administrator_user_id AND u.organization_id=o.id CROSS JOIN roles r
        WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_BENEFIT_PLANS'""")

def downgrade():
    raise RuntimeError("Published plan history requires a forward fix or an isolated pre-upgrade restore")
