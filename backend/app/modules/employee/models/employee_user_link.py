from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKeyConstraint, Index, String, text, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class EmployeeUserLink(Base):
    __tablename__ = "employee_user_links"
    __table_args__ = (
        ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_employee_user_links_employee_org", ondelete="RESTRICT"),
        ForeignKeyConstraint(["user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_employee_user_links_user_org", ondelete="RESTRICT"),
        ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_employee_user_links_created_by_org"),
        Index("uq_employee_user_links_current_employee", "organization_id", "employee_id", unique=True, postgresql_where=text("ended_at IS NULL")),
        Index("uq_employee_user_links_current_user", "organization_id", "user_id", unique=True, postgresql_where=text("ended_at IS NULL")),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    employee_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
