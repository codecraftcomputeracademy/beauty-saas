"""Persist sessions and login budgets, and split sensitive administration grants."""

from alembic import op
import sqlalchemy as sa

revision = "3a71d4be920c"
down_revision = "f28a1d6c9b40"
branch_labels = None
depends_on = None


def upgrade():
    # Duplicate case-insensitive identities must be resolved explicitly by the tenant.
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT organization_id FROM users GROUP BY organization_id, lower(username) HAVING count(*) > 1)
        THEN RAISE EXCEPTION 'Conflicting usernames differ only in case. Resolve affected accounts before upgrading.';
        END IF;
    END $$""")
    op.create_index("uq_users_org_username_lower", "users", ["organization_id", sa.text("lower(username)")], unique=True)
    op.create_table("user_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id", "organization_id"], ["users.id", "users.organization_id"],
                                name="fk_user_sessions_account", ondelete="CASCADE"))
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"])
    op.create_table("login_attempt_buckets",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_login_attempt_buckets_expires_at", "login_attempt_buckets", ["expires_at"])
    op.execute("""
        CREATE FUNCTION revoke_account_sessions() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            DELETE FROM user_sessions WHERE user_id = NEW.id AND organization_id = NEW.organization_id;
            RETURN NEW;
        END $$""")
    op.execute("""
        CREATE TRIGGER revoke_account_sessions AFTER UPDATE ON users
        FOR EACH ROW WHEN (OLD.password_hash IS DISTINCT FROM NEW.password_hash
            OR OLD.status IS DISTINCT FROM NEW.status
            OR OLD.force_password_change IS DISTINCT FROM NEW.force_password_change)
        EXECUTE FUNCTION revoke_account_sessions()""")
    op.execute("""
        INSERT INTO permissions (id, code, name, module, status) VALUES
        (gen_random_uuid(), 'ROLE_VIEW', 'View role definitions', 'AUTHORIZATION', 'ACTIVE'),
        (gen_random_uuid(), 'ROLE_MANAGE', 'Manage role details and status', 'AUTHORIZATION', 'ACTIVE'),
        (gen_random_uuid(), 'ROLE_PERMISSION_MANAGE', 'Change role permissions', 'AUTHORIZATION', 'ACTIVE'),
        (gen_random_uuid(), 'USER_PASSWORD_RESET', 'Reset user passwords', 'USER', 'ACTIVE')
        """)
    # New powers belong only to the designated owner of each existing tenant.
    op.execute("""
        INSERT INTO roles (id, organization_id, code, name, role_type, status)
        VALUES (gen_random_uuid(), NULL, 'PLATFORM_OWNER_SECURITY', 'Owner security administration', 'SYSTEM', 'ACTIVE')
        """)
    op.execute("""
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
        WHERE r.organization_id IS NULL AND r.code = 'PLATFORM_OWNER_SECURITY'
          AND p.code IN ('ROLE_VIEW','ROLE_MANAGE','ROLE_PERMISSION_MANAGE','USER_PASSWORD_RESET')
        """)
    op.execute("""
        INSERT INTO role_assignments (id, organization_id, user_id, role_id, status)
        SELECT gen_random_uuid(), o.id, u.id, r.id, 'ACTIVE'
        FROM organizations o JOIN users u ON u.id = o.administrator_user_id AND u.organization_id = o.id
        CROSS JOIN roles r WHERE r.organization_id IS NULL AND r.code = 'PLATFORM_OWNER_SECURITY'
        """)


def downgrade():
    # Downgrade would revive legacy bearer tokens and discard security history.
    raise RuntimeError("Security migration requires a forward fix or an isolated pre-upgrade restore.")
