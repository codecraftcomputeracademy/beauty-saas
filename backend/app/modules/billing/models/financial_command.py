"""Durable outcomes for manually recorded financial commands."""
from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKeyConstraint, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class FinancialCommand(Base):
    __tablename__ = "financial_commands"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_financial_commands_branch"),
        ForeignKeyConstraint(["actor_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_financial_commands_actor"),
    )
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    idempotency_key: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    actor_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    command_type: Mapped[str] = mapped_column(String(40), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
