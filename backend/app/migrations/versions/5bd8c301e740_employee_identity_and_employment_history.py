"""normalize employee account data and preserve employment/account history"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "5bd8c301e740"
down_revision = "4a81bc09d622"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("principal_type", sa.String(20), server_default="EXTERNAL", nullable=False))
    op.create_check_constraint("ck_users_principal_type", "users", "principal_type IN ('EMPLOYEE', 'EXTERNAL')")

    op.create_table(
        "employee_employments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("employment_type", sa.String(30), nullable=True),
        sa.Column("department", sa.String(100), nullable=True),
        sa.Column("reporting_manager_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column("ended_on", sa.Date(), nullable=True),
        sa.Column("status", sa.String(20), server_default="ACTIVE", nullable=False),
        sa.Column("probation_end_date", sa.Date(), nullable=True),
        sa.Column("confirmation_date", sa.Date(), nullable=True),
        sa.Column("exit_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('ACTIVE', 'ENDED')", name="ck_employee_employments_status"),
        sa.CheckConstraint("ended_on IS NULL OR started_on <= ended_on", name="ck_employee_employments_dates"),
        sa.ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_employments_employee_org", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reporting_manager_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_employments_manager_org"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "organization_id", name="uq_employee_employments_id_org"),
    )
    op.create_index("ix_employee_employments_organization_id", "employee_employments", ["organization_id"])
    op.create_index("ix_employee_employments_employee_id", "employee_employments", ["employee_id"])
    op.create_index("ix_employee_employments_reporting_manager_id", "employee_employments", ["reporting_manager_id"])
    op.create_index("uq_employee_employments_current", "employee_employments", ["organization_id", "employee_id"], unique=True, postgresql_where=sa.text("status = 'ACTIVE'"))

    op.execute(sa.text("""
        INSERT INTO employee_employments
          (id, organization_id, employee_id, employment_type, department, reporting_manager_id,
           started_on, ended_on, status, probation_end_date, confirmation_date, exit_reason)
        SELECT gen_random_uuid(), organization_id, id, employment_type, department, reporting_manager_id,
               COALESCE(joined_on, created_at::date), exit_date,
               CASE WHEN status = 'ACTIVE' AND exit_date IS NULL THEN 'ACTIVE' ELSE 'ENDED' END,
               probation_end_date, confirmation_date, exit_reason
        FROM employees
    """))

    op.create_table(
        "employee_user_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_reason", sa.String(200), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_user_links_employee_org", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_employee_user_links_user_org", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_employee_user_links_created_by_org"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_employee_user_links_organization_id", "employee_user_links", ["organization_id"])
    op.create_index("ix_employee_user_links_employee_id", "employee_user_links", ["employee_id"])
    op.create_index("ix_employee_user_links_user_id", "employee_user_links", ["user_id"])
    op.create_index("uq_employee_user_links_current_employee", "employee_user_links", ["organization_id", "employee_id"], unique=True, postgresql_where=sa.text("ended_at IS NULL"))
    op.create_index("uq_employee_user_links_current_user", "employee_user_links", ["organization_id", "user_id"], unique=True, postgresql_where=sa.text("ended_at IS NULL"))
    op.execute(sa.text("""
        INSERT INTO employee_user_links (id, organization_id, employee_id, user_id, linked_at, ended_at, ended_reason)
        SELECT gen_random_uuid(), e.organization_id, e.id, e.user_id, e.created_at,
               CASE WHEN e.status = 'ACTIVE' AND e.exit_date IS NULL AND e.user_id <> o.administrator_user_id THEN NULL ELSE now() END,
               CASE WHEN e.user_id = o.administrator_user_id THEN 'Organization owner retained as standalone user'
                    WHEN e.status <> 'ACTIVE' OR e.exit_date IS NOT NULL THEN 'Employee inactive during identity migration' ELSE NULL END
        FROM employees e JOIN organizations o ON o.id = e.organization_id
        WHERE e.user_id IS NOT NULL
    """))
    op.execute(sa.text("""
        UPDATE users u SET status = 'INACTIVE'
        FROM employees e
        JOIN organizations o ON o.id = e.organization_id
        WHERE e.user_id = u.id AND (e.status <> 'ACTIVE' OR e.exit_date IS NOT NULL) AND u.id <> o.administrator_user_id
    """))
    op.execute(sa.text("""
        UPDATE users u SET principal_type = CASE
          WHEN EXISTS (SELECT 1 FROM employee_user_links l WHERE l.user_id = u.id)
           AND NOT EXISTS (SELECT 1 FROM organizations o WHERE o.administrator_user_id = u.id)
          THEN 'EMPLOYEE' ELSE 'EXTERNAL' END
    """))
    op.execute(sa.text("""
        UPDATE employees e SET user_id = NULL
        FROM organizations o
        WHERE o.id = e.organization_id
          AND (e.status <> 'ACTIVE' OR e.exit_date IS NOT NULL OR e.user_id = o.administrator_user_id)
    """))
    op.execute(sa.text("UPDATE employees SET status = 'INACTIVE' WHERE status = 'ACTIVE' AND exit_date IS NOT NULL"))

    op.create_table(
        "external_user_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=True),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("phone", sa.String(30), nullable=True),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("affiliation", sa.String(200), nullable=True),
        sa.Column("relationship_type", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_external_user_profiles_user_org", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "organization_id", name="uq_external_user_profiles_user_org"),
    )
    op.create_index("ix_external_user_profiles_organization_id", "external_user_profiles", ["organization_id"])
    op.create_index("ix_external_user_profiles_user_id", "external_user_profiles", ["user_id"])
    op.execute(sa.text("""
        INSERT INTO external_user_profiles
          (id, organization_id, user_id, display_name, email, phone, email_verified_at, phone_verified_at)
        SELECT gen_random_uuid(), u.organization_id, u.id, u.display_name, u.email, u.phone, u.email_verified_at, u.phone_verified_at
        FROM users u WHERE u.principal_type = 'EXTERNAL'
          AND (NOT EXISTS (SELECT 1 FROM employee_user_links l WHERE l.user_id = u.id)
               OR EXISTS (SELECT 1 FROM organizations o WHERE o.administrator_user_id = u.id))
    """))

    op.drop_constraint("fk_employees_manager_same_org", "employees", type_="foreignkey")
    op.drop_index("ix_employees_reporting_manager_id", table_name="employees")
    for column in ("joined_on", "employment_type", "department", "reporting_manager_id", "probation_end_date", "confirmation_date", "exit_date", "exit_reason"):
        op.drop_column("employees", column)
    for column in ("email", "phone", "first_name", "last_name", "display_name", "email_verified_at", "phone_verified_at"):
        op.drop_column("users", column)


def downgrade() -> None:
    # This migration moves user profile data and employment history into new
    # tables. Downgrade is intentionally blocked to prevent data loss.
    raise RuntimeError("This data migration cannot be downgraded safely; restore from backup instead.")
