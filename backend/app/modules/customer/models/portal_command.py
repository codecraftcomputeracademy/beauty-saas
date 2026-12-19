"""Immutable receipts for customer scheduling commands; not a second visit ledger."""
from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class CustomerPortalCommand(Base):
    __tablename__ = "customer_portal_commands"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "organization_id"], ["customer_portal_accounts.id", "customer_portal_accounts.organization_id"], name="fk_portal_command_account"),
        ForeignKeyConstraint(["appointment_id", "organization_id"], ["appointments.id", "appointments.organization_id"], name="fk_portal_command_appointment"),
        UniqueConstraint("organization_id", "account_id", "operation_key", name="uq_portal_command_key"),
        CheckConstraint("kind IN ('BOOK','RESCHEDULE','CANCEL')", name="ck_portal_command_kind"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    account_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    appointment_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    operation_key: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    intent_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    result: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
