from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKeyConstraint, Index, Integer, Numeric, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base


class InvoiceCredit(Base):
    __tablename__ = "invoice_credits"
    __table_args__ = (
        ForeignKeyConstraint(["invoice_id","organization_id","branch_id"], ["invoices.id","invoices.organization_id","invoices.branch_id"], name="fk_invoice_credits_invoice"),
        ForeignKeyConstraint(["actor_user_id","organization_id"], ["users.id","users.organization_id"], name="fk_invoice_credits_actor"),
        UniqueConstraint("id","organization_id","invoice_id", name="uq_invoice_credits_scope"),
        CheckConstraint("amount > 0 AND tax_amount >= 0 AND tax_amount <= amount",name="ck_invoice_credits_amount"),
        CheckConstraint("kind IN ('CREDIT','VOID')",name="ck_invoice_credits_kind"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),primary_key=True,default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False,index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False,index=True)
    invoice_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False,index=True)
    kind: Mapped[str] = mapped_column(String(10),nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12,2),nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12,2),nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3),nullable=False)
    reason: Mapped[str] = mapped_column(String(250),nullable=False)
    stock_returned: Mapped[bool] = mapped_column(Boolean,nullable=False,default=False)
    actor_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())


class PaymentReturn(Base):
    __tablename__ = "payment_returns"
    __table_args__ = (
        ForeignKeyConstraint(["payment_id","organization_id","invoice_id"], ["invoice_payments.id","invoice_payments.organization_id","invoice_payments.invoice_id"],name="fk_payment_returns_payment"),
        ForeignKeyConstraint(["invoice_id","organization_id","branch_id"], ["invoices.id","invoices.organization_id","invoices.branch_id"],name="fk_payment_returns_invoice"),
        ForeignKeyConstraint(["credit_id","organization_id","invoice_id"], ["invoice_credits.id","invoice_credits.organization_id","invoice_credits.invoice_id"],name="fk_payment_returns_credit"),
        ForeignKeyConstraint(["actor_user_id","organization_id"], ["users.id","users.organization_id"],name="fk_payment_returns_actor"),
        CheckConstraint("amount > 0",name="ck_payment_returns_amount"),
        CheckConstraint("method IN ('CASH','CARD','UPI','BANK_TRANSFER','OTHER','DEPOSIT')",name="ck_payment_returns_method"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),primary_key=True,default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False,index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False,index=True)
    invoice_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False,index=True)
    payment_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False,index=True)
    credit_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True),nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12,2),nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3),nullable=False)
    method: Mapped[str] = mapped_column(String(20),nullable=False)
    reference: Mapped[str | None] = mapped_column(String(100),nullable=True)
    reason: Mapped[str] = mapped_column(String(250),nullable=False)
    actor_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())


class BranchBillingSettings(Base):
    __tablename__ = "branch_billing_settings"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id","organization_id"], ["branches.id","branches.organization_id"], name="fk_billing_settings_branch"),
        CheckConstraint("default_tax_rate_percent >= 0 AND default_tax_rate_percent <= 100", name="ck_billing_settings_tax"),
    )
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),primary_key=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),primary_key=True)
    default_tax_rate_percent: Mapped[Decimal] = mapped_column(Numeric(5,2),nullable=False,default=Decimal("0"))
    allow_credit_sales: Mapped[bool] = mapped_column(Boolean,nullable=False,default=True)


class BillingDayClose(Base):
    __tablename__ = "billing_day_closes"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id","organization_id"], ["branches.id","branches.organization_id"], name="fk_billing_day_closes_branch"),
        ForeignKeyConstraint(["closed_by_user_id","organization_id"], ["users.id","users.organization_id"], name="fk_billing_day_closes_actor"),
        ForeignKeyConstraint(["reopened_by_user_id","organization_id"], ["users.id","users.organization_id"], name="fk_billing_day_closes_reopened"),
        UniqueConstraint("organization_id","branch_id","business_date","revision",name="uq_billing_day_close_revision"),
        Index("uq_billing_day_close_active","organization_id","branch_id","business_date",unique=True,postgresql_where=text("reopened_at IS NULL")),
        CheckConstraint("opening_float >= 0 AND revision > 0",name="ck_billing_day_close_values"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),primary_key=True,default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    business_date: Mapped[date] = mapped_column(Date,nullable=False)
    revision: Mapped[int] = mapped_column(Integer,nullable=False)
    currency_code: Mapped[str] = mapped_column(String(3),nullable=False)
    opening_float: Mapped[Decimal] = mapped_column(Numeric(12,2),nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSONB,nullable=False)
    counted: Mapped[dict] = mapped_column(JSONB,nullable=False)
    variance: Mapped[dict] = mapped_column(JSONB,nullable=False)
    reason: Mapped[str | None] = mapped_column(String(250),nullable=True)
    closed_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True),nullable=False)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),nullable=False,server_default=func.now())
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True),nullable=True)
    reopened_by_user_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True),nullable=True)
    reopen_reason: Mapped[str | None] = mapped_column(String(250),nullable=True)
