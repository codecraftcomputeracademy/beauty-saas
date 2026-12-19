from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ConfigurationAuditEvent(Base):
    """Append-only event record for configuration governance actions."""

    __tablename__ = "configuration_audit_events"
    __table_args__ = (
        ForeignKeyConstraint(["actor_customer_account_id", "organization_id"],
            ["customer_portal_accounts.id", "customer_portal_accounts.organization_id"], name="fk_audit_customer_actor"),
        CheckConstraint("actor_user_id IS NULL OR actor_customer_account_id IS NULL", name="ck_audit_actor_kind"),
        # Already installed by migration e4b82d6f1a30; keep metadata in sync.
        ForeignKeyConstraint(
            ["branch_id", "organization_id"],
            ["branches.id", "branches.organization_id"],
            name="fk_config_audit_branch_org",
            ondelete="CASCADE",
        ),
        Index("ix_config_audit_org_created", "organization_id", "created_at"),
        Index("ix_config_audit_request", "change_request_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    branch_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    change_request_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("configuration_change_requests.id", ondelete="SET NULL"), nullable=True)
    actor_user_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    actor_customer_account_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(20), nullable=False)
    subject_key: Mapped[str] = mapped_column(String(120), nullable=False)
    previous_values: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    new_values: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    details: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
