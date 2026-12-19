"""Portal credentials reference Customer; no duplicated personal profile."""
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Index, Integer, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class CustomerPortalAccount(Base):
    __tablename__ = "customer_portal_accounts"
    __table_args__ = (
        ForeignKeyConstraint(["customer_id", "organization_id"], ["customers.id", "customers.organization_id"], name="fk_portal_account_customer"),
        ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_portal_account_creator"),
        UniqueConstraint("id", "organization_id", name="uq_portal_account_scope"),
        UniqueConstraint("customer_id", "organization_id", name="uq_portal_customer_account"),
        UniqueConstraint("organization_id", "username", name="uq_portal_username"),
        CheckConstraint("status IN ('INVITED','ACTIVE','DISABLED') AND generation > 0", name="ck_portal_account_state"),
        CheckConstraint("status <> 'ACTIVE' OR (username IS NOT NULL AND password_hash IS NOT NULL AND recovery_code_hash IS NOT NULL)", name="ck_portal_account_credentials"),
        CheckConstraint("(recovery_email IS NULL) = (recovery_email_verified_at IS NULL)", name="ck_portal_verified_email"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    customer_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    username: Mapped[str | None] = mapped_column(String(64))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    recovery_code_hash: Mapped[str | None] = mapped_column(String(64))
    recovery_email: Mapped[str | None] = mapped_column(String(320))
    recovery_email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="INVITED")
    generation: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())


class CustomerPortalSession(Base):
    __tablename__ = "customer_portal_sessions"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "organization_id"], ["customer_portal_accounts.id", "customer_portal_accounts.organization_id"], name="fk_portal_session_account"),
        CheckConstraint("generation > 0", name="ck_portal_session_generation"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    account_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


class CustomerPortalChallenge(Base):
    __tablename__ = "customer_portal_challenges"
    __table_args__ = (
        ForeignKeyConstraint(["account_id", "organization_id"], ["customer_portal_accounts.id", "customer_portal_accounts.organization_id"], name="fk_portal_challenge_account"),
        ForeignKeyConstraint(["requested_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_portal_challenge_requester"),
        ForeignKeyConstraint(["approved_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_portal_challenge_approver"),
        CheckConstraint("kind IN ('ACTIVATE','REMOTE_RECOVERY','IN_PERSON_RECOVERY','EMAIL_VERIFY','EMAIL_RESET')", name="ck_portal_challenge_kind"),
        CheckConstraint("status IN ('PENDING_APPROVAL','APPROVED','CONSUMED','REVOKED') AND generation > 0", name="ck_portal_challenge_state"),
        CheckConstraint("kind NOT IN ('REMOTE_RECOVERY','IN_PERSON_RECOVERY') OR status NOT IN ('APPROVED','CONSUMED') OR approved_by_user_id IS NOT NULL", name="ck_portal_recovery_approval"),
        UniqueConstraint("token_hash", name="uq_portal_challenge_secret"),
        Index("ix_portal_pending_recovery", "organization_id", "created_at", postgresql_where=text("kind = 'REMOTE_RECOVERY' AND status = 'PENDING_APPROVAL'")),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    account_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    generation: Mapped[int] = mapped_column(Integer, nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    email_target: Mapped[str | None] = mapped_column(String(320))
    requested_by_user_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    approved_by_user_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    reason: Mapped[str | None] = mapped_column(String(500))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
