from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Index, String, Integer, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class CustomerConsentEvent(Base):
    __tablename__ = "customer_consent_events"
    __table_args__ = (
        UniqueConstraint("organization_id","customer_id","contact_point_id","purpose","channel","revision",name="uq_customer_consent_revision"),
        CheckConstraint("revision > 0",name="ck_customer_consent_revision"),
        ForeignKeyConstraint(["customer_id","organization_id"],["customers.id","customers.organization_id"],name="fk_consent_customer_org"),
        ForeignKeyConstraint(["contact_point_id","organization_id"],["contact_points.id","contact_points.organization_id"],name="fk_consent_contact_org"),
        ForeignKeyConstraint(["actor_user_id","organization_id"],["users.id","users.organization_id"],name="fk_consent_actor_org"),
        CheckConstraint("purpose IN ('APPOINTMENT','MARKETING') AND channel IN ('SMS','WHATSAPP','EMAIL','CALL') AND decision IN ('GRANTED','DENIED')",name="ck_consent_values"),
        Index("ix_consent_customer_scope","organization_id","customer_id","contact_point_id","purpose","channel","recorded_at"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),primary_key=True,default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    customer_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    contact_point_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    purpose: Mapped[str] = mapped_column(String(20),nullable=False)
    channel: Mapped[str] = mapped_column(String(20),nullable=False)
    decision: Mapped[str] = mapped_column(String(20),nullable=False)
    revision: Mapped[int] = mapped_column(Integer,nullable=False)
    evidence: Mapped[str] = mapped_column(String(500),nullable=False)
    actor_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,server_default=func.clock_timestamp())
