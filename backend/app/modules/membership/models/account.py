"""Retained customer contracts and append-only benefit evidence."""
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4
from sqlalchemy import CheckConstraint, Index, text, Date, DateTime, ForeignKeyConstraint, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base

class BenefitAccount(Base):
    __tablename__ = "benefit_accounts"
    __table_args__ = (
        ForeignKeyConstraint(["customer_id","organization_id"],["customers.id","customers.organization_id"],name="fk_benefit_account_customer"),
        ForeignKeyConstraint(["purchase_invoice_id","organization_id","selling_branch_id"],["invoices.id","invoices.organization_id","invoices.branch_id"],name="fk_benefit_account_invoice"),
        ForeignKeyConstraint(["plan_version_id","organization_id"],["benefit_plan_versions.id","benefit_plan_versions.organization_id"],name="fk_benefit_account_plan"),
        ForeignKeyConstraint(["created_by_user_id","organization_id"],["users.id","users.organization_id"],name="fk_benefit_account_actor"),
        UniqueConstraint("id","organization_id",name="uq_benefit_account_scope"),
        UniqueConstraint("organization_id","purchase_invoice_id",name="uq_benefit_account_purchase"),
        CheckConstraint("kind IN ('MEMBERSHIP','PACKAGE') AND status IN ('OPEN','CANCELLED') AND revision > 0",name="ck_benefit_account_state"),
        CheckConstraint("jsonb_typeof(terms) = 'object'",name="ck_benefit_account_terms"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),primary_key=True,default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    customer_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False,index=True)
    selling_branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    purchase_invoice_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    plan_version_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    kind: Mapped[str] = mapped_column(String(20),nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3),nullable=False)
    status: Mapped[str] = mapped_column(String(20),nullable=False,default="OPEN")
    terms: Mapped[dict] = mapped_column(JSONB,nullable=False)
    started_on: Mapped[date | None] = mapped_column(Date,nullable=True)
    revision: Mapped[int] = mapped_column(Integer,nullable=False,default=1)
    created_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())

class BenefitEvent(Base):
    __tablename__ = "benefit_events"
    __table_args__ = (
        ForeignKeyConstraint(["account_id","organization_id"],["benefit_accounts.id","benefit_accounts.organization_id"],name="fk_benefit_event_account"),
        ForeignKeyConstraint(["branch_id","organization_id"],["branches.id","branches.organization_id"],name="fk_benefit_event_branch"),
        ForeignKeyConstraint(["service_id","organization_id"],["services.id","services.organization_id"],name="fk_benefit_event_service"),
        ForeignKeyConstraint(["invoice_id","organization_id","branch_id"],["invoices.id","invoices.organization_id","invoices.branch_id"],name="fk_benefit_event_invoice"),
        ForeignKeyConstraint(["invoice_line_id","organization_id","invoice_id"],["invoice_lines.id","invoice_lines.organization_id","invoice_lines.invoice_id"],name="fk_benefit_event_line"),
        ForeignKeyConstraint(["source_event_id","organization_id","account_id"],["benefit_events.id","benefit_events.organization_id","benefit_events.account_id"],name="fk_benefit_event_source"),
        ForeignKeyConstraint(["actor_user_id","organization_id"],["users.id","users.organization_id"],name="fk_benefit_event_actor"),
        Index('uq_benefit_event_once','organization_id','account_id','event_type',unique=True,postgresql_where=text("event_type IN ('PURCHASED','ACTIVATED','CANCELLED')")),
        Index('uq_benefit_event_grant','organization_id','account_id','service_id',unique=True,postgresql_where=text("event_type = 'GRANTED'")),
        Index('uq_benefit_event_restoration','organization_id','source_event_id',unique=True,postgresql_where=text('source_event_id IS NOT NULL')),
        Index('uq_benefit_event_redemption','organization_id','invoice_line_id',unique=True,postgresql_where=text("event_type = 'REDEEMED'")),
        Index('uq_benefit_event_member_use','organization_id','account_id','invoice_id',unique=True,postgresql_where=text("event_type = 'MEMBERSHIP_USED'")),
        UniqueConstraint("id","organization_id","account_id",name="uq_benefit_event_scope"),
        UniqueConstraint("organization_id","account_id","event_key",name="uq_benefit_event_key"),
        CheckConstraint("event_type IN ('PURCHASED','GRANTED','ACTIVATED','REDEEMED','RESTORED','MEMBERSHIP_USED','MEMBERSHIP_REVERSED','PAUSED','RESUMED','BRANCHES_OVERRIDDEN','CANCELLED')",name="ck_benefit_event_type"),
        CheckConstraint("net_value >= 0 AND tax_value >= 0 AND jsonb_typeof(details) = 'object'",name="ck_benefit_event_values"),
        CheckConstraint("(event_type = 'GRANTED' AND service_id IS NOT NULL AND quantity_delta > 0) OR (event_type = 'REDEEMED' AND service_id IS NOT NULL AND quantity_delta < 0 AND invoice_line_id IS NOT NULL AND invoice_id IS NOT NULL) OR (event_type = 'RESTORED' AND service_id IS NOT NULL AND quantity_delta > 0 AND source_event_id IS NOT NULL) OR (event_type NOT IN ('GRANTED','REDEEMED','RESTORED') AND quantity_delta = 0)",name="ck_benefit_event_quantity"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),primary_key=True,default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    account_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False,index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    service_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True),nullable=True)
    invoice_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True),nullable=True)
    invoice_line_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True),nullable=True)
    source_event_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True),nullable=True)
    event_type: Mapped[str] = mapped_column(String(30),nullable=False)
    event_key: Mapped[str] = mapped_column(String(100),nullable=False)
    quantity_delta: Mapped[int] = mapped_column(Integer,nullable=False,default=0)
    net_value: Mapped[Decimal] = mapped_column(Numeric(12,2),nullable=False,default=Decimal("0"))
    tax_value: Mapped[Decimal] = mapped_column(Numeric(12,2),nullable=False,default=Decimal("0"))
    details: Mapped[dict] = mapped_column(JSONB,nullable=False,default=dict)
    reason: Mapped[str | None] = mapped_column(String(500),nullable=True)
    actor_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())
