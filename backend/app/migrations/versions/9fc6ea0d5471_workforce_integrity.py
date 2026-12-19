"""Preserve workforce assignment periods and isolate private document access."""
from alembic import op
import sqlalchemy as sa

revision = "9fc6ea0d5471"
down_revision = "8eb5d9fc4360"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    for table in ("employee_branch_assignments", "employee_service_assignments"):
        invalid = connection.execute(sa.text(f"SELECT count(*) FROM {table} WHERE to_date < from_date")).scalar_one()
        if invalid:
            raise RuntimeError(f"Review invalid dates in {table}; no history will be rewritten automatically")
    duplicate = connection.execute(sa.text("""
        SELECT count(*) FROM (
            SELECT organization_id, employee_id, branch_id FROM employee_branch_assignments
            WHERE status='ACTIVE' AND to_date IS NULL
            GROUP BY organization_id,employee_id,branch_id HAVING count(*)>1
        ) duplicates
    """)).scalar_one()
    if duplicate:
        raise RuntimeError("Review duplicate active employee branch assignments before upgrading")
    op.create_check_constraint("ck_employee_branch_dates", "employee_branch_assignments", "to_date IS NULL OR to_date >= from_date")
    op.create_check_constraint("ck_employee_service_dates", "employee_service_assignments", "to_date IS NULL OR to_date >= from_date")
    op.create_index("uq_employee_branch_current", "employee_branch_assignments",
        ["organization_id","employee_id","branch_id"], unique=True,
        postgresql_where=sa.text("status = 'ACTIVE' AND to_date IS NULL"))
    op.drop_constraint("uq_employee_service_assignment", "employee_service_assignments", type_="unique")
    op.create_index("uq_employee_service_current", "employee_service_assignments",
        ["organization_id","employee_id","branch_id","service_id"], unique=True,
        postgresql_where=sa.text("status = 'ACTIVE' AND to_date IS NULL"))
    for code, name in (("EMPLOYEE_DOCUMENT_VIEW", "View employee documents"),
                       ("EMPLOYEE_DOCUMENT_MANAGE", "Manage employee documents")):
        connection.execute(sa.text("""
            INSERT INTO permissions(id,code,name,module,status)
            VALUES(gen_random_uuid(),:code,:name,'EMPLOYEE','ACTIVE') ON CONFLICT(code) DO NOTHING
        """), {"code": code, "name": name})
    # Never enrich a shared owner/delegate role. Only designated owners receive
    # the isolated system role; other HR administrators need explicit delegation.
    for statement in """
        INSERT INTO roles(id,organization_id,code,name,role_type,status)
        VALUES(gen_random_uuid(),NULL,'PLATFORM_OWNER_WORKFORCE','Owner workforce document controls','SYSTEM','ACTIVE');
        INSERT INTO role_permissions(role_id,permission_id)
        SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
        WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_WORKFORCE'
          AND p.code IN ('EMPLOYEE_DOCUMENT_VIEW','EMPLOYEE_DOCUMENT_MANAGE');
        INSERT INTO role_assignments(id,organization_id,user_id,role_id,status)
        SELECT gen_random_uuid(),o.id,u.id,r.id,'ACTIVE' FROM organizations o
        JOIN users u ON u.id=o.administrator_user_id AND u.organization_id=o.id
        CROSS JOIN roles r WHERE r.organization_id IS NULL AND r.code='PLATFORM_OWNER_WORKFORCE';
    """.split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade():
    raise RuntimeError("Workforce history requires a forward fix or isolated pre-upgrade restore")
