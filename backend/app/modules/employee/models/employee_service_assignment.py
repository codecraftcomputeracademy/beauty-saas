from datetime import date, datetime
from uuid import UUID, uuid4
from sqlalchemy import Date, DateTime, ForeignKey, ForeignKeyConstraint, String, UniqueConstraint, Index, CheckConstraint, text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base

class EmployeeServiceAssignment(Base):
    __tablename__ = "employee_service_assignments"
    __table_args__ = (
        ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_service_assignments_employee_org"),
        ForeignKeyConstraint(["service_id", "organization_id"], ["services.id", "services.organization_id"], name="fk_employee_service_assignments_service_org"),
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_employee_service_assignments_branch_org"),
        Index("uq_employee_service_current", "organization_id", "employee_id", "branch_id", "service_id", unique=True, postgresql_where=text("status = 'ACTIVE' AND to_date IS NULL")),
        CheckConstraint("to_date IS NULL OR to_date >= from_date", name="ck_employee_service_dates"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    service_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    skill_level: Mapped[str | None] = mapped_column(String(30), nullable=True)
    from_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    to_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
