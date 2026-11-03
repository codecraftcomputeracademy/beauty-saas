from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Date,
    DateTime,
    Boolean,
    Text,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.orm import relationship

from app.models.base import Base


class Employee(Base):
    __tablename__ = "employees"

    __table_args__ = (
        UniqueConstraint(
            "id",
            "organization_id",
            name="uq_employees_id_organization",
        ),

        UniqueConstraint(
            "organization_id",
            "employee_code",
            name="uq_employees_organization_code",
        ),

        ForeignKeyConstraint(
            ["user_id", "organization_id"],
            ["users.id", "users.organization_id"],
            name="fk_employees_user_same_org",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    organization_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("organizations.id"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True),
        nullable=True,
        unique=True,
        index=True,
    )

    employment_records = relationship(
        "EmployeeEmployment",
        back_populates="employee",
        foreign_keys="EmployeeEmployment.employee_id",
        order_by="EmployeeEmployment.started_on",
        lazy="selectin",
    )

    employee_code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    first_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    last_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    display_name: Mapped[str | None] = mapped_column(
        String(200),
        nullable=True,
    )

    picture_file_key: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    phone: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    email: Mapped[str | None] = mapped_column(
        String(320),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="ACTIVE",
    )

    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(30), nullable=True)
    alternate_phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    address_line_1: Mapped[str | None] = mapped_column(String(250), nullable=True)
    address_line_2: Mapped[str | None] = mapped_column(String(250), nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    country_code: Mapped[str] = mapped_column(String(2), nullable=False, default="IN")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    @property
    def current_employment(self):
        active = [item for item in self.employment_records if item.status == "ACTIVE"]
        return active[-1] if active else (self.employment_records[-1] if self.employment_records else None)

    @property
    def joined_on(self): return self.current_employment.started_on if self.current_employment else None
    @property
    def employment_type(self): return self.current_employment.employment_type if self.current_employment else None
    @property
    def reporting_manager_id(self): return self.current_employment.reporting_manager_id if self.current_employment else None
    @property
    def department(self): return self.current_employment.department if self.current_employment else None
    @property
    def probation_end_date(self): return self.current_employment.probation_end_date if self.current_employment else None
    @property
    def confirmation_date(self): return self.current_employment.confirmation_date if self.current_employment else None
    @property
    def exit_date(self): return self.current_employment.ended_on if self.current_employment else None
    @property
    def exit_reason(self): return self.current_employment.exit_reason if self.current_employment else None

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
