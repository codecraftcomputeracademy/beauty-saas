"""Versioned membership policy governance, without changing existing purchases."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "a0d7fb1e6582"
down_revision = "9fc6ea0d5471"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("membership_policy_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scope", sa.String(20), nullable=False),
        sa.Column("scope_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("organization_revision", sa.Integer(), nullable=False),
        sa.Column("policy_values", postgresql.JSONB(), nullable=False),
        sa.Column("override_grants", postgresql.JSONB(), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], name="fk_membership_policy_organization"),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_membership_policy_branch"),
        sa.ForeignKeyConstraint(["actor_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_membership_policy_actor"),
        sa.UniqueConstraint("organization_id", "scope", "scope_id", "revision", name="uq_membership_policy_revision"),
        sa.CheckConstraint("(scope = 'ORGANIZATION' AND branch_id IS NULL AND scope_id = organization_id) OR (scope = 'BRANCH' AND branch_id IS NOT NULL AND scope_id = branch_id)", name="ck_membership_policy_scope"),
        sa.CheckConstraint("revision > 0 AND organization_revision >= 0", name="ck_membership_policy_revision"),
        sa.CheckConstraint("jsonb_typeof(policy_values) = 'object' AND jsonb_typeof(override_grants) = 'object'", name="ck_membership_policy_objects"),
    )
    op.create_index("ix_membership_policy_latest", "membership_policy_versions", ["organization_id","branch_id","revision"])
    op.execute("""CREATE FUNCTION protect_membership_policy_history() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Membership policy history is append-only' USING ERRCODE='23514'; END $$""")
    op.execute("""CREATE TRIGGER protect_membership_policy_history BEFORE UPDATE OR DELETE ON membership_policy_versions
        FOR EACH ROW EXECUTE FUNCTION protect_membership_policy_history()""")
    for code, name in (
        ("MEMBERSHIP_POLICY_VIEW", "View membership and package policies"),
        ("MEMBERSHIP_POLICY_MANAGE", "Manage membership and package policies"),
    ):
        op.get_bind().execute(sa.text("""INSERT INTO permissions(id,code,name,module,status)
            VALUES(gen_random_uuid(),:code,:name,'MEMBERSHIP','ACTIVE') ON CONFLICT(code) DO NOTHING"""),
            {"code": code, "name": name})
    op.execute("""INSERT INTO roles(id,organization_id,code,name,role_type,status)
        VALUES(gen_random_uuid(),NULL,'PLATFORM_OWNER_MEMBERSHIPS','Owner membership controls','SYSTEM','ACTIVE')""")
    op.execute("""INSERT INTO role_permissions(role_id,permission_id)
        SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
        WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_MEMBERSHIPS'
        AND p.code IN ('MEMBERSHIP_POLICY_VIEW','MEMBERSHIP_POLICY_MANAGE')""")
    op.execute("""INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),o.id,u.id,r.id,'ACTIVE' FROM organizations o
        JOIN users u ON u.id=o.administrator_user_id AND u.organization_id=o.id CROSS JOIN roles r
        WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_MEMBERSHIPS'""")

def downgrade():
    raise RuntimeError("Policy history requires a forward fix or an isolated pre-upgrade restore")
