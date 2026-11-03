from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class BranchCapabilityOverride(Base):
    """Explicit branch-level state for capabilities that permit overrides."""

    __tablename__ = "branch_capability_overrides"
    __table_args__ = (
        UniqueConstraint("branch_id", "capability_id", name="uq_branch_capability_override"),
        CheckConstraint("configured_state IN ('ENABLED', 'DISABLED')", name="ck_branch_capability_override_state"),
        ForeignKeyConstraint(
            ["branch_id", "organization_id"],
            ["branches.id", "branches.organization_id"],
            name="fk_branch_capability_override_branch_org",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    capability_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), ForeignKey("capability_definitions.id", ondelete="RESTRICT"), nullable=False, index=True)
    configured_state: Mapped[str] = mapped_column(String(20), nullable=False)
    updated_by_user_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
