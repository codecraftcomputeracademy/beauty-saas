from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class CapabilityDependency(Base):
    """Directed dependency: capability_id requires depends_on_capability_id."""

    __tablename__ = "capability_dependencies"
    __table_args__ = (
        CheckConstraint("capability_id <> depends_on_capability_id", name="ck_capability_dependency_not_self"),
        ForeignKeyConstraint(["capability_id"], ["capability_definitions.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["depends_on_capability_id"], ["capability_definitions.id"], ondelete="RESTRICT"),
    )

    capability_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    depends_on_capability_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
