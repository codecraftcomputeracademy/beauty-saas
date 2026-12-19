from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKeyConstraint, String, Text, UniqueConstraint, func, text, Index
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class EmployeeEmployment(Base):
    __tablename__ = "employee_employments"
    __table_args__ = (
        ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_employments_employee_org", ondelete="RESTRICT"),
        ForeignKeyConstraint(["reporting_manager_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_employments_manager_org"),
        CheckConstraint("status IN ('ACTIVE', 'ENDED')", name="ck_employee_employments_status"),
        CheckConstraint("ended_on IS NULL OR started_on <= ended_on", name="ck_employee_employments_dates"),
        UniqueConstraint("id", "organization_id", name="uq_employee_employments_id_org"),
        Index("uq_employee_employments_current", "organization_id", "employee_id", unique=True, postgresql_where=text("status = 'ACTIVE'")),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    employment_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    department: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reporting_manager_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True, index=True)
    started_on: Mapped[date] = mapped_column(Date, nullable=False)
    ended_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    probation_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    confirmation_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    exit_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    employee = relationship("Employee", back_populates="employment_records", foreign_keys=[employee_id])
