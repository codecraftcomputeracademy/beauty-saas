"""complete employee management profile, assignments and records

Revision ID: f1a2b3c4d5e6
Revises: cef3f2efd5ca
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "f1a2b3c4d5e6"
down_revision = "cef3f2efd5ca"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Extended personal and employment profile fields.
    columns = [
        sa.Column("reporting_manager_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("gender", sa.String(30), nullable=True),
        sa.Column("alternate_phone", sa.String(30), nullable=True),
        sa.Column("address_line_1", sa.String(250), nullable=True),
        sa.Column("address_line_2", sa.String(250), nullable=True),
        sa.Column("city", sa.String(100), nullable=True),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("postal_code", sa.String(20), nullable=True),
        sa.Column("country_code", sa.String(2), server_default="IN", nullable=False),
        sa.Column("employment_type", sa.String(30), nullable=True),
        sa.Column("department", sa.String(100), nullable=True),
        sa.Column("probation_end_date", sa.Date(), nullable=True),
        sa.Column("confirmation_date", sa.Date(), nullable=True),
        sa.Column("exit_date", sa.Date(), nullable=True),
        sa.Column("exit_reason", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
    ]
    for column in columns:
        op.add_column("employees", column)
    op.create_index("ix_employees_reporting_manager_id", "employees", ["reporting_manager_id"])
    op.create_foreign_key("fk_employees_manager_same_org", "employees", "employees", ["reporting_manager_id", "organization_id"], ["id", "organization_id"])

    op.create_unique_constraint(
        "uq_employee_schedule_exception_employee_branch_date",
        "employee_schedule_exceptions",
        ["organization_id", "employee_id", "branch_id", "exception_date"],
    )
    op.add_column("employee_work_schedules", sa.Column("break_starts_at", sa.Time(), nullable=True))
    op.add_column("employee_work_schedules", sa.Column("break_ends_at", sa.Time(), nullable=True))
    op.create_check_constraint(
        "ck_employee_work_schedules_break_times", "employee_work_schedules",
        "(break_starts_at IS NULL AND break_ends_at IS NULL) OR "
        "(break_starts_at IS NOT NULL AND break_ends_at IS NOT NULL "
        "AND starts_at <= break_starts_at AND break_starts_at < break_ends_at "
        "AND break_ends_at <= ends_at)",
    )

    op.create_table(
        "employee_service_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("service_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("skill_level", sa.String(30), nullable=True),
        sa.Column("from_date", sa.Date(), nullable=False),
        sa.Column("to_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(20), server_default="ACTIVE", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_service_assignments_employee_org"),
        sa.ForeignKeyConstraint(["service_id", "organization_id"], ["services.id", "services.organization_id"], name="fk_employee_service_assignments_service_org"),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_employee_service_assignments_branch_org"),
        sa.UniqueConstraint("organization_id", "employee_id", "branch_id", "service_id", name="uq_employee_service_assignment"),
    )
    for col in ("organization_id", "employee_id", "branch_id", "service_id"):
        op.create_index(f"ix_employee_service_assignments_{col}", "employee_service_assignments", [col])

    op.create_table(
        "employee_compensations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("pay_type", sa.String(30), server_default="MONTHLY", nullable=False),
        sa.Column("base_salary", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("service_commission_percent", sa.Numeric(5, 2), server_default="0", nullable=False),
        sa.Column("product_commission_percent", sa.Numeric(5, 2), server_default="0", nullable=False),
        sa.Column("currency_code", sa.String(3), server_default="INR", nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_compensations_employee_org"),
        sa.CheckConstraint("base_salary >= 0", name="ck_employee_compensations_salary_nonnegative"),
        sa.CheckConstraint("service_commission_percent >= 0 AND service_commission_percent <= 100", name="ck_employee_compensations_service_commission_range"),
        sa.CheckConstraint("product_commission_percent >= 0 AND product_commission_percent <= 100", name="ck_employee_compensations_product_commission_range"),
        sa.CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="ck_employee_compensations_effective_dates"),
    )
    op.create_index("ix_employee_compensations_organization_id", "employee_compensations", ["organization_id"])
    op.create_index("ix_employee_compensations_employee_id", "employee_compensations", ["employee_id"])

    op.create_table(
        "employee_emergency_contacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("relationship", sa.String(50), nullable=False),
        sa.Column("phone", sa.String(30), nullable=False),
        sa.Column("alternate_phone", sa.String(30), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_emergency_contacts_employee_org"),
    )
    op.create_index("ix_employee_emergency_contacts_organization_id", "employee_emergency_contacts", ["organization_id"])
    op.create_index("ix_employee_emergency_contacts_employee_id", "employee_emergency_contacts", ["employee_id"])

    op.create_table(
        "employee_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_type", sa.String(50), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("content_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_documents_employee_org"),
    )
    op.create_index("ix_employee_documents_organization_id", "employee_documents", ["organization_id"])
    op.create_index("ix_employee_documents_employee_id", "employee_documents", ["employee_id"])

    # Permission catalog entries are registered explicitly through the frontend.


def downgrade() -> None:
    op.drop_index("ix_employee_documents_employee_id", table_name="employee_documents")
    op.drop_index("ix_employee_documents_organization_id", table_name="employee_documents")
    op.drop_table("employee_documents")
    op.drop_index("ix_employee_emergency_contacts_employee_id", table_name="employee_emergency_contacts")
    op.drop_index("ix_employee_emergency_contacts_organization_id", table_name="employee_emergency_contacts")
    op.drop_table("employee_emergency_contacts")
    op.drop_index("ix_employee_compensations_employee_id", table_name="employee_compensations")
    op.drop_index("ix_employee_compensations_organization_id", table_name="employee_compensations")
    op.drop_table("employee_compensations")
    for col in ("organization_id", "employee_id", "branch_id", "service_id"):
        op.drop_index(f"ix_employee_service_assignments_{col}", table_name="employee_service_assignments")
    op.drop_table("employee_service_assignments")
    op.drop_constraint("uq_employee_schedule_exception_employee_branch_date", "employee_schedule_exceptions", type_="unique")
    op.drop_constraint("ck_employee_work_schedules_break_times", "employee_work_schedules", type_="check")
    op.drop_column("employee_work_schedules", "break_ends_at")
    op.drop_column("employee_work_schedules", "break_starts_at")
    op.drop_constraint("fk_employees_manager_same_org", "employees", type_="foreignkey")
    op.drop_index("ix_employees_reporting_manager_id", table_name="employees")
    for name in ("notes", "exit_reason", "exit_date", "confirmation_date", "probation_end_date", "reporting_manager_id", "department", "employment_type", "country_code", "postal_code", "state", "city", "address_line_2", "address_line_1", "alternate_phone", "gender", "date_of_birth"):
        op.drop_column("employees", name)
