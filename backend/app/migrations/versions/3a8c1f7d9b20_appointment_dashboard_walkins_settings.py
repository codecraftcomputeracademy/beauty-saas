"""appointment dashboard, service statuses, walk-in queue and settings"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "3a8c1f7d9b20"
down_revision = ("ab72d01e8c41", "4c7f2a9d1e30")
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TYPE appointment_status ADD VALUE IF NOT EXISTS 'CHECKED_IN'")
    op.add_column("appointments", sa.Column("booking_source", sa.String(length=30), server_default="APPOINTMENT", nullable=False))
    op.create_index("ix_appointments_booking_source", "appointments", ["booking_source"], unique=False)
    op.add_column("appointment_services", sa.Column("status", sa.String(length=20), server_default="PENDING", nullable=False))
    op.add_column("appointment_services", sa.Column("skipped_reason", sa.String(length=500), nullable=True))
    op.create_index("ix_appointment_services_status", "appointment_services", ["status"], unique=False)
    op.create_table(
        "appointment_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scope_key", sa.String(length=80), nullable=False),
        sa.Column("settings", sa.JSON(), nullable=False),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_appointment_settings_branch"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "scope_key", name="uq_appointment_settings_scope"),
    )
    op.create_index("ix_appointment_settings_organization_id", "appointment_settings", ["organization_id"], unique=False)
    op.create_index("ix_appointment_settings_branch_id", "appointment_settings", ["branch_id"], unique=False)
    op.create_table(
        "walk_in_queue_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("branch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("customer_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("appointment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("queue_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="WAITING", nullable=False),
        sa.Column("arrived_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("priority", sa.Integer(), server_default="0", nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_walkin_branch"),
        sa.ForeignKeyConstraint(["customer_id", "organization_id"], ["customers.id", "customers.organization_id"], name="fk_walkin_customer"),
        sa.ForeignKeyConstraint(["appointment_id", "organization_id"], ["appointments.id", "appointments.organization_id"], name="fk_walkin_appointment"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "organization_id", name="uq_walkin_id_organization"),
        sa.UniqueConstraint("organization_id", "branch_id", "queue_number", name="uq_walkin_branch_queue_number"),
    )
    for column in ("organization_id", "branch_id", "customer_id", "appointment_id", "status", "arrived_at"):
        op.create_index(f"ix_walk_in_queue_entries_{column}", "walk_in_queue_entries", [column], unique=False)


def downgrade():
    for column in ("organization_id", "branch_id", "customer_id", "appointment_id", "status", "arrived_at"):
        op.drop_index(f"ix_walk_in_queue_entries_{column}", table_name="walk_in_queue_entries")
    op.drop_table("walk_in_queue_entries")
    op.drop_index("ix_appointment_settings_branch_id", table_name="appointment_settings")
    op.drop_index("ix_appointment_settings_organization_id", table_name="appointment_settings")
    op.drop_table("appointment_settings")
    op.drop_index("ix_appointment_services_status", table_name="appointment_services")
    op.drop_column("appointment_services", "skipped_reason")
    op.drop_column("appointment_services", "status")
    op.drop_index("ix_appointments_booking_source", table_name="appointments")
    op.drop_column("appointments", "booking_source")
