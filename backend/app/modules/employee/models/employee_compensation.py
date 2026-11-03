from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4
from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, ForeignKeyConstraint, Numeric, String, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base

class EmployeeCompensation(Base):
    __tablename__ = "employee_compensations"
    __table_args__ = (
        ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_compensations_employee_org"),
        CheckConstraint("base_salary >= 0", name="ck_employee_compensations_salary_nonnegative"),
        CheckConstraint("service_commission_percent >= 0 AND service_commission_percent <= 100", name="ck_employee_compensations_service_commission_range"),
        CheckConstraint("product_commission_percent >= 0 AND product_commission_percent <= 100", name="ck_employee_compensations_product_commission_range"),
        CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="ck_employee_compensations_effective_dates"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False, index=True)
    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    pay_type: Mapped[str] = mapped_column(String(30), nullable=False, default="MONTHLY")
    base_salary: Mapped[Decimal] = mapped_column(Numeric(12,2), nullable=False, default=0)
    service_commission_percent: Mapped[Decimal] = mapped_column(Numeric(5,2), nullable=False, default=0)
    product_commission_percent: Mapped[Decimal] = mapped_column(Numeric(5,2), nullable=False, default=0)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    effective_from: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
