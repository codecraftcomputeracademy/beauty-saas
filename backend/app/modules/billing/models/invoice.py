from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKeyConstraint, Numeric, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_invoices_branch_org"),
        ForeignKeyConstraint(["customer_id", "organization_id"], ["customers.id", "customers.organization_id"], name="fk_invoices_customer_org"),
        ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_invoices_created_by_org"),
        ForeignKeyConstraint(["appointment_id", "organization_id"], ["appointments.id", "appointments.organization_id"], name="fk_invoices_appointment_org"),
        UniqueConstraint("organization_id", "branch_id", "invoice_number", name="uq_invoices_branch_number"),
        UniqueConstraint("id", "organization_id", name="uq_invoices_id_org"),
        UniqueConstraint("id", "organization_id", "branch_id", name="uq_invoices_id_org_branch"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_invoices_idempotency"),
        UniqueConstraint("organization_id", "appointment_id", name="uq_invoices_appointment"),
        CheckConstraint("subtotal >= 0 AND prepaid_amount >= 0 AND prepaid_amount + discount_amount <= subtotal AND discount_amount >= 0 AND tax_amount >= 0 AND balance_carried_amount >= 0 AND transferred_amount >= 0 AND total_amount >= 0 AND paid_amount >= 0 AND credited_amount >= 0 AND credited_tax_amount >= 0 AND credited_tax_amount <= tax_amount AND credited_amount <= total_amount - balance_carried_amount AND paid_amount + transferred_amount + credited_amount <= total_amount", name="ck_invoices_amounts"),
        CheckConstraint("discount_type IN ('NONE', 'FIXED', 'PERCENT') AND discount_value >= 0 AND tax_rate_percent >= 0 AND tax_rate_percent <= 100", name="ck_invoices_discount_type"),
        CheckConstraint("status IN ('UNPAID', 'PARTIALLY_PAID', 'PAID', 'SETTLED', 'CREDITED', 'VOID')", name="ck_invoices_status"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    customer_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True, index=True)
    appointment_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True, index=True)
    invoice_number: Mapped[str] = mapped_column(String(40), nullable=False)
    customer_name_snapshot: Mapped[str | None] = mapped_column(String(300), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), nullable=False)
    prepaid_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"), server_default="0")
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_type: Mapped[str] = mapped_column(String(10), nullable=False, default="NONE")
    discount_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    tax_rate_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0"))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    balance_carried_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    transferred_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    credited_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"), server_default="0")
    credited_tax_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"), server_default="0")
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="UNPAID", index=True)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    created_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    idempotency_key: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    request_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"
    __table_args__ = (
        ForeignKeyConstraint(["invoice_id", "organization_id", "branch_id"], ["invoices.id", "invoices.organization_id", "invoices.branch_id"], name="fk_invoice_lines_invoice_org_branch", ondelete="CASCADE"),
        ForeignKeyConstraint(["branch_service_id", "organization_id", "branch_id"], ["branch_services.id", "branch_services.organization_id", "branch_services.branch_id"], name="fk_invoice_lines_branch_service_org_branch"),
        ForeignKeyConstraint(["product_id", "organization_id"], ["products.id", "products.organization_id"], name="fk_invoice_lines_product_org"),
        ForeignKeyConstraint(["appointment_service_id", "organization_id"], ["appointment_services.id", "appointment_services.organization_id"], name="fk_invoice_lines_appointment_service_org"),
        ForeignKeyConstraint(["employee_id", "organization_id"], ["employees.id", "employees.organization_id"], name="fk_invoice_lines_employee_org"),
        UniqueConstraint("organization_id", "appointment_service_id", name="uq_invoice_lines_appointment_service"),
        ForeignKeyConstraint(["plan_version_id","organization_id"],["benefit_plan_versions.id","benefit_plan_versions.organization_id"],name="fk_invoice_line_plan_version"),
        ForeignKeyConstraint(["package_account_id","organization_id"],["benefit_accounts.id","benefit_accounts.organization_id"],name="fk_invoice_line_package_account"),
        ForeignKeyConstraint(["membership_account_id","organization_id"],["benefit_accounts.id","benefit_accounts.organization_id"],name="fk_invoice_line_membership_account"),
        UniqueConstraint("id","organization_id","invoice_id",name="uq_invoice_line_scope"),
        CheckConstraint("num_nonnulls(branch_service_id, product_id, plan_version_id) = 1",name="ck_invoice_lines_single_item_type"),
        CheckConstraint("prepaid_amount >= 0 AND benefit_discount_amount >= 0 AND prepaid_amount + discount_amount <= quantity * unit_price AND benefit_discount_amount <= discount_amount",name="ck_invoice_line_benefit_amounts"),
        CheckConstraint("(package_account_id IS NULL AND prepaid_amount = 0) OR (package_account_id IS NOT NULL AND branch_service_id IS NOT NULL)",name="ck_invoice_line_package"),
        CheckConstraint("(membership_account_id IS NULL AND benefit_discount_amount = 0) OR (membership_account_id IS NOT NULL AND branch_service_id IS NOT NULL)",name="ck_invoice_line_membership"),
        CheckConstraint("quantity > 0 AND unit_price >= 0 AND discount_amount >= 0 AND line_total >= 0", name="ck_invoice_lines_amounts"),
        CheckConstraint("discount_type IN ('NONE', 'FIXED', 'PERCENT') AND discount_value >= 0", name="ck_invoice_lines_discount_type"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    invoice_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    branch_service_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    product_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True, index=True)
    appointment_service_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True, index=True)
    plan_version_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True),nullable=True)
    package_account_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True),nullable=True)
    membership_account_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True),nullable=True)
    prepaid_amount: Mapped[Decimal] = mapped_column(Numeric(12,2),nullable=False,default=Decimal("0"),server_default="0")
    benefit_discount_amount: Mapped[Decimal] = mapped_column(Numeric(12,2),nullable=False,default=Decimal("0"),server_default="0")
    service_name: Mapped[str] = mapped_column(String(150), nullable=False)
    quantity: Mapped[int] = mapped_column(nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    discount_type: Mapped[str] = mapped_column(String(10), nullable=False, default="NONE")
    discount_value: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False, default=Decimal("0"))
    employee_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True, index=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)


class InvoicePayment(Base):
    __tablename__ = "invoice_payments"
    __table_args__ = (
        ForeignKeyConstraint(["invoice_id", "organization_id"], ["invoices.id", "invoices.organization_id"], name="fk_invoice_payments_invoice_org", ondelete="CASCADE"),
        ForeignKeyConstraint(["received_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_invoice_payments_received_by_org"),
        UniqueConstraint("id", "organization_id", "invoice_id", name="uq_invoice_payments_scope"),
        CheckConstraint("amount > 0", name="ck_invoice_payments_amount"),
        CheckConstraint("method IN ('CASH', 'CARD', 'UPI', 'BANK_TRANSFER', 'OTHER', 'DEPOSIT')", name="ck_invoice_payments_method"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    invoice_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    method: Mapped[str] = mapped_column(String(20), nullable=False)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    received_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class InvoiceBalanceTransfer(Base):
    __tablename__ = "invoice_balance_transfers"
    __table_args__ = (
        ForeignKeyConstraint(["source_invoice_id", "organization_id", "branch_id"], ["invoices.id", "invoices.organization_id", "invoices.branch_id"], name="fk_invoice_balance_transfers_source"),
        ForeignKeyConstraint(["target_invoice_id", "organization_id", "branch_id"], ["invoices.id", "invoices.organization_id", "invoices.branch_id"], name="fk_invoice_balance_transfers_target"),
        ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_invoice_balance_transfers_user"),
        CheckConstraint("amount > 0", name="ck_invoice_balance_transfers_amount"),
        UniqueConstraint("organization_id", "source_invoice_id", "target_invoice_id", name="uq_invoice_balance_transfers_pair"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    source_invoice_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    target_invoice_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    created_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class CustomerDepositTransaction(Base):
    __tablename__ = "customer_deposit_transactions"
    __table_args__ = (
        ForeignKeyConstraint(["customer_id", "organization_id"], ["customers.id", "customers.organization_id"], name="fk_customer_deposit_transactions_customer"),
        ForeignKeyConstraint(["branch_id", "organization_id"], ["branches.id", "branches.organization_id"], name="fk_customer_deposit_transactions_branch"),
        ForeignKeyConstraint(["invoice_id", "organization_id"], ["invoices.id", "invoices.organization_id"], name="fk_customer_deposit_transactions_invoice"),
        ForeignKeyConstraint(["created_by_user_id", "organization_id"], ["users.id", "users.organization_id"], name="fk_customer_deposit_transactions_user"),
        UniqueConstraint("id", "organization_id", name="uq_customer_deposit_transactions_scope"),
        ForeignKeyConstraint(["source_transaction_id","organization_id"], ["customer_deposit_transactions.id","customer_deposit_transactions.organization_id"], name="fk_customer_deposit_source"),
        CheckConstraint("transaction_type != 'REFUND' OR (amount < 0 AND source_transaction_id IS NOT NULL AND method IS NOT NULL AND currency_code IS NOT NULL)", name="ck_customer_deposit_refund"),
        CheckConstraint("transaction_type != 'RESTORE' OR (amount > 0 AND invoice_id IS NOT NULL)", name="ck_customer_deposit_restore"),
        CheckConstraint("amount <> 0", name="ck_customer_deposit_transactions_amount"),
        CheckConstraint("transaction_type IN ('ADJUSTMENT', 'APPLY', 'RECEIPT', 'RESTORE', 'REFUND')", name="ck_customer_deposit_transactions_type"),
        CheckConstraint("transaction_type != 'RECEIPT' OR (amount > 0 AND method IN ('CASH', 'CARD', 'UPI', 'BANK_TRANSFER', 'OTHER') AND method IS NOT NULL AND currency_code IS NOT NULL)", name="ck_customer_deposit_receipt"),
        CheckConstraint("transaction_type != 'APPLY' OR (amount < 0 AND invoice_id IS NOT NULL)", name="ck_customer_deposit_application"),
    )
    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    branch_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    customer_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False, index=True)
    invoice_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True, index=True)
    currency_code: Mapped[str | None] = mapped_column(String(3), nullable=True)
    method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    source_transaction_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    reason: Mapped[str] = mapped_column(String(250), nullable=False)
    created_by_user_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
