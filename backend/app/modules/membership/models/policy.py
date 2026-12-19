"""Versioned policy evidence. Customer contracts will reference resolved snapshots."""
from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Index, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class MembershipPolicyVersion(Base):
    __tablename__ = "membership_policy_versions"
    __table_args__ = (
        Index("ix_membership_policy_latest", "organization_id", "branch_id", "revision"),
        ForeignKeyConstraint(["organization_id"], ["organizations.id"], name="fk_membership_policy_organization"),
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_membership_policy_branch"),
        ForeignKeyConstraint(["actor_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_membership_policy_actor"),
        UniqueConstraint("organization_id", "scope", "scope_id", "revision", name="uq_membership_policy_revision"),
        CheckConstraint("(scope = 'ORGANIZATION' AND branch_id IS NULL AND scope_id = organization_id) OR (scope = 'BRANCH' AND branch_id IS NOT NULL AND scope_id = branch_id)", name="ck_membership_policy_scope"),
        CheckConstraint("revision > 0 AND organization_revision >= 0", name="ck_membership_policy_revision"),
        CheckConstraint("jsonb_typeof(policy_values) = 'object' AND jsonb_typeof(override_grants) = 'object'", name="ck_membership_policy_objects"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    branch_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    scope: Mapped[str] = mapped_column(String(20), nullable=False)
    scope_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    organization_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    values: Mapped[dict] = mapped_column("policy_values", JSONB, nullable=False)
    override_grants: Mapped[dict] = mapped_column(JSONB, nullable=False)
    actor_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
