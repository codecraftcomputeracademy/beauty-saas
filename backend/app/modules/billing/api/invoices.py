from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.billing.models import CustomerDepositTransaction, Invoice, InvoiceBalanceTransfer, InvoiceLine, InvoicePayment
from app.modules.billing.services.invoice_calculations import calculate_discount, calculate_invoice_totals
from app.modules.inventory.models import BranchProductBalance, BranchProductPrice, InventoryMovement, Product
from app.modules.catalog.models.branch_service import BranchService
from app.modules.catalog.models.service import Service
from app.modules.customer.models.customer import Customer
from app.modules.organization.models.branch import Branch
from app.modules.employee.models.employee import Employee
from app.modules.employee.models.employee_branch_assignment import EmployeeBranchAssignment
from app.modules.scheduling.api.appointment_permissions import accessible_branch_ids, ensure_branch_permission
from app.modules.scheduling.models.appointment import Appointment, AppointmentStatus
from app.modules.scheduling.models.appointment_service import AppointmentService

router = APIRouter(prefix="/billing", tags=["Salon Billing"])
CENT = Decimal("0.01")


class InvoiceLineIn(BaseModel):
    branch_service_id: UUID
    appointment_service_id: UUID | None = None
    quantity: int = Field(ge=1, le=99)
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    discount_type: str = Field(default="NONE", pattern="^(NONE|FIXED|PERCENT)$")
    discount_value: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    employee_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=500)


class ProductInvoiceLineIn(BaseModel):
    product_id: UUID
    quantity: int = Field(ge=1, le=99)
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    discount_type: str = Field(default="NONE", pattern="^(NONE|FIXED|PERCENT)$")
    discount_value: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    notes: str | None = Field(default=None, max_length=500)


class PaymentIn(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    method: str = Field(pattern="^(CASH|CARD|UPI|BANK_TRANSFER|OTHER)$")
    reference: str | None = Field(default=None, max_length=100)


class DepositAdjustmentIn(BaseModel):
    amount: Decimal = Field(ne=0, max_digits=12, decimal_places=2)
    reason: str = Field(min_length=3, max_length=250)


class InvoiceCreate(BaseModel):
    branch_id: UUID
    customer_id: UUID | None = None
    appointment_id: UUID | None = None
    lines: list[InvoiceLineIn] = Field(default_factory=list, max_length=50)
    product_lines: list[ProductInvoiceLineIn] = Field(default_factory=list, max_length=50)
    payments: list[PaymentIn] = Field(default_factory=list, max_length=10)
    discount_type: str = Field(default="NONE", pattern="^(NONE|FIXED|PERCENT)$")
    discount_value: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    tax_rate_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100, max_digits=5, decimal_places=2)
    carry_forward_balance: bool = False
    deposit_amount: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    notes: str | None = Field(default=None, max_length=1000)
    idempotency_key: UUID | None = None

    @model_validator(mode="after")
    def validate_invoice_lines(self):
        if not self.lines and not self.product_lines and not self.carry_forward_balance:
            raise ValueError("Add at least one service or retail product")
        ids = [line.branch_service_id for line in self.lines]
        if self.appointment_id is None and len(ids) != len(set(ids)):
            raise ValueError("Add each service once and adjust its quantity")
        product_ids = [line.product_id for line in self.product_lines]
        if len(product_ids) != len(set(product_ids)):
            raise ValueError("Add each product once and adjust its quantity")
        if self.product_lines and self.idempotency_key is None:
            raise ValueError("Retail product invoices require an idempotency_key")
        if self.appointment_id is not None:
            if self.idempotency_key is None:
                raise ValueError("Appointment checkout requires an idempotency_key")
            if not self.lines or any(line.appointment_service_id is None for line in self.lines):
                raise ValueError("Appointment checkout service lines must reference their appointment service")
            if len({line.appointment_service_id for line in self.lines}) != len(self.lines):
                raise ValueError("An appointment service can only be billed once")
        elif any(line.appointment_service_id is not None for line in self.lines):
            raise ValueError("appointment_service_id requires appointment_id")
        return self


def _invoice_out(invoice: Invoice, lines: list[InvoiceLine], payments: list[InvoicePayment], customer_name: str | None = None):
    return {
        "id": str(invoice.id), "invoice_number": invoice.invoice_number, "branch_id": str(invoice.branch_id),
        "appointment_id": str(invoice.appointment_id) if invoice.appointment_id else None,
        "customer_id": str(invoice.customer_id) if invoice.customer_id else None, "customer_name": customer_name or "Walk-in customer",
        "currency_code": invoice.currency_code, "subtotal": str(invoice.subtotal), "discount_type": invoice.discount_type,
        "discount_value": str(invoice.discount_value), "discount_amount": str(invoice.discount_amount),
        "tax_rate_percent": str(invoice.tax_rate_percent), "tax_amount": str(invoice.tax_amount), "total_amount": str(invoice.total_amount),
        "balance_carried_amount": str(invoice.balance_carried_amount), "transferred_amount": str(invoice.transferred_amount),
        "paid_amount": str(invoice.paid_amount), "balance_due": str(invoice.total_amount - invoice.paid_amount - invoice.transferred_amount),
        "status": invoice.status, "notes": invoice.notes, "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
        "lines": [{"id": str(line.id), "branch_service_id": str(line.branch_service_id) if line.branch_service_id else None,
                   "appointment_service_id": str(line.appointment_service_id) if line.appointment_service_id else None,
                   "product_id": str(line.product_id) if line.product_id else None, "item_type": "PRODUCT" if line.product_id else "SERVICE", "service_name": line.service_name,
                   "quantity": line.quantity, "unit_price": str(line.unit_price), "discount_type": line.discount_type,
                   "discount_value": str(line.discount_value), "discount_amount": str(line.discount_amount),
                   "employee_id": str(line.employee_id) if line.employee_id else None, "notes": line.notes,
                   "line_total": str(line.line_total)} for line in lines],
        "payments": [{"id": str(p.id), "amount": str(p.amount), "method": p.method, "reference": p.reference,
                      "received_at": p.received_at.isoformat() if p.received_at else None} for p in payments],
    }


def _refresh_invoice_status(invoice: Invoice) -> None:
    amount_due = invoice.total_amount - invoice.paid_amount - invoice.transferred_amount
    if amount_due <= 0:
        invoice.status = "SETTLED" if invoice.transferred_amount > 0 and invoice.paid_amount < invoice.total_amount else "PAID"
    elif invoice.paid_amount > 0 or invoice.transferred_amount > 0:
        invoice.status = "PARTIALLY_PAID"
    else:
        invoice.status = "UNPAID"


async def _invoice_details(session: AsyncSession, invoice: Invoice) -> dict:
    lines = (await session.execute(select(InvoiceLine).where(InvoiceLine.organization_id == invoice.organization_id, InvoiceLine.invoice_id == invoice.id).order_by(InvoiceLine.id))).scalars().all()
    payments = (await session.execute(select(InvoicePayment).where(InvoicePayment.organization_id == invoice.organization_id, InvoicePayment.invoice_id == invoice.id).order_by(InvoicePayment.received_at))).scalars().all()
    customer = None
    if invoice.customer_id:
        customer = (await session.execute(select(Customer).where(Customer.organization_id == invoice.organization_id, Customer.id == invoice.customer_id))).scalar_one_or_none()
    customer_name = (customer.display_name or f"{customer.first_name} {customer.last_name or ''}".strip()) if customer else None
    return _invoice_out(invoice, lines, payments, customer_name)


@router.get("/context")
async def billing_context(branch_id: UUID | None = None, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    allowed = await accessible_branch_ids(session, current, "BILLING_CREATE")
    branches = (await session.execute(select(Branch).where(Branch.organization_id == current.organization_id, Branch.id.in_(allowed), Branch.status == "ACTIVE").order_by(Branch.name))).scalars().all() if allowed else []
    if branch_id is None:
        branch_id = branches[0].id if branches else None
    if branch_id is not None:
        await ensure_branch_permission(session, current, "BILLING_CREATE", branch_id)
        if branch_id not in {b.id for b in branches}:
            raise HTTPException(status_code=404, detail="Branch not found")
    services = []
    products = []
    employees = []
    currency_code = branches[0].currency_code if branches else "INR"
    if branch_id:
        branch = next(b for b in branches if b.id == branch_id)
        currency_code = branch.currency_code
        rows = (await session.execute(select(BranchService, Service).join(Service, (Service.id == BranchService.service_id) & (Service.organization_id == BranchService.organization_id)).where(BranchService.organization_id == current.organization_id, BranchService.branch_id == branch_id, BranchService.status.is_(True), Service.status == "ACTIVE").order_by(Service.name))).all()
        services = [{"id": str(bs.id), "service_name": svc.name, "price": str(bs.price), "duration_minutes": bs.duration_minutes or svc.duration_minutes} for bs, svc in rows]
        employee_access = await accessible_branch_ids(session, current, "EMPLOYEE_VIEW")
        employee_rows = (await session.execute(
            select(Employee).join(EmployeeBranchAssignment, (EmployeeBranchAssignment.employee_id == Employee.id) & (EmployeeBranchAssignment.organization_id == Employee.organization_id))
            .where(Employee.organization_id == current.organization_id, Employee.status == "ACTIVE",
                   EmployeeBranchAssignment.branch_id == branch_id, EmployeeBranchAssignment.status == "ACTIVE",
                   EmployeeBranchAssignment.from_date <= date.today(),
                   (EmployeeBranchAssignment.to_date.is_(None) | (EmployeeBranchAssignment.to_date >= date.today())))
            .order_by(Employee.first_name, Employee.last_name)
        )).scalars().unique().all() if branch_id in employee_access else []
        employees = [{"id": str(employee.id), "name": employee.display_name or f"{employee.first_name} {employee.last_name or ''}".strip()} for employee in employee_rows]
        sellable_branches = await accessible_branch_ids(session, current, "PRODUCT_SELL")
        if branch_id in sellable_branches:
            product_rows = (await session.execute(
                select(Product, BranchProductPrice, func.coalesce(BranchProductBalance.quantity_on_hand, 0))
                .join(BranchProductPrice, (BranchProductPrice.product_id == Product.id) & (BranchProductPrice.organization_id == Product.organization_id) & (BranchProductPrice.branch_id == branch_id) & (BranchProductPrice.status == "ACTIVE"))
                .outerjoin(BranchProductBalance, (BranchProductBalance.product_id == Product.id) & (BranchProductBalance.organization_id == Product.organization_id) & (BranchProductBalance.branch_id == branch_id))
                .where(Product.organization_id == current.organization_id, Product.product_type == "RETAIL", Product.status == "ACTIVE")
                .order_by(Product.name)
            )).all()
            products = [{"id": str(product.id), "product_code": product.product_code, "name": product.name,
                         "unit_of_measure": product.unit_of_measure, "price": str(price.price),
                         "quantity_on_hand": str(quantity)} for product, price, quantity in product_rows]
    return {"branches": [{"id": str(b.id), "name": b.name, "currency_code": b.currency_code} for b in branches], "branch_id": str(branch_id) if branch_id else None, "currency_code": currency_code, "services": services, "products": products, "employees": employees}


@router.get("/customers/{customer_id}/account-summary")
async def customer_account_summary(customer_id: UUID, branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "BILLING_CREATE", branch_id)
    customer = (await session.execute(select(Customer).where(
        Customer.id == customer_id, Customer.organization_id == current.organization_id,
        Customer.status == "ACTIVE",
    ))).scalar_one_or_none()
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    invoices = (await session.execute(select(Invoice).where(
        Invoice.organization_id == current.organization_id, Invoice.branch_id == branch_id,
        Invoice.customer_id == customer_id,
        Invoice.total_amount > Invoice.paid_amount + Invoice.transferred_amount,
    ).order_by(Invoice.created_at))).scalars().all()
    outstanding = sum((invoice.total_amount - invoice.paid_amount - invoice.transferred_amount for invoice in invoices), Decimal("0.00"))
    deposit_balance = await session.scalar(select(func.coalesce(func.sum(CustomerDepositTransaction.amount), 0)).where(
        CustomerDepositTransaction.organization_id == current.organization_id,
        CustomerDepositTransaction.branch_id == branch_id,
        CustomerDepositTransaction.customer_id == customer_id,
    ))
    return {
        "customer_id": str(customer.id), "branch_id": str(branch_id),
        "outstanding_balance": str(outstanding), "deposit_balance": str(deposit_balance or Decimal("0.00")),
        "open_invoices": [{"id": str(invoice.id), "invoice_number": invoice.invoice_number,
                           "balance_due": str(invoice.total_amount - invoice.paid_amount - invoice.transferred_amount),
                           "created_at": invoice.created_at.isoformat() if invoice.created_at else None}
                          for invoice in invoices],
    }


@router.post("/customers/{customer_id}/deposits/adjustment", status_code=status.HTTP_201_CREATED)
async def adjust_customer_deposit(customer_id: UUID, branch_id: UUID, request: DepositAdjustmentIn,
                                  current: CurrentUserContext = Depends(get_current_user_context),
                                  session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "BILLING_CREATE", branch_id)
    customer = (await session.execute(select(Customer).where(
        Customer.id == customer_id, Customer.organization_id == current.organization_id,
        Customer.status == "ACTIVE",
    ).with_for_update())).scalar_one_or_none()
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    current_balance = await session.scalar(select(func.coalesce(func.sum(CustomerDepositTransaction.amount), 0)).where(
        CustomerDepositTransaction.organization_id == current.organization_id,
        CustomerDepositTransaction.branch_id == branch_id,
        CustomerDepositTransaction.customer_id == customer_id,
    ))
    amount = request.amount.quantize(CENT, rounding=ROUND_HALF_UP)
    if (current_balance or Decimal("0")) + amount < 0:
        raise HTTPException(status_code=422, detail="Deposit adjustment cannot make the customer deposit negative")
    session.add(CustomerDepositTransaction(
        organization_id=current.organization_id, branch_id=branch_id, customer_id=customer_id,
        transaction_type="ADJUSTMENT", amount=amount, reason=request.reason.strip(),
        created_by_user_id=current.user_id,
    ))
    await session.commit()
    return {"customer_id": str(customer_id), "branch_id": str(branch_id),
            "deposit_balance": str((current_balance or Decimal("0")) + amount)}


@router.get("/appointments/{appointment_id}/checkout-context")
async def appointment_checkout_context(appointment_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    appointment = (await session.execute(select(Appointment).where(
        Appointment.id == appointment_id, Appointment.organization_id == current.organization_id,
    ))).scalar_one_or_none()
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found")
    await ensure_branch_permission(session, current, "APPOINTMENT_VIEW", appointment.branch_id)
    await ensure_branch_permission(session, current, "BILLING_CREATE", appointment.branch_id)
    customer = (await session.execute(select(Customer).where(
        Customer.id == appointment.customer_id, Customer.organization_id == current.organization_id,
    ))).scalar_one_or_none()
    lines = (await session.execute(select(AppointmentService, BranchService, Service)
        .join(BranchService, (BranchService.id == AppointmentService.branch_service_id)
              & (BranchService.organization_id == AppointmentService.organization_id)
              & (BranchService.branch_id == AppointmentService.branch_id))
        .join(Service, (Service.id == BranchService.service_id) & (Service.organization_id == BranchService.organization_id))
        .where(AppointmentService.organization_id == current.organization_id,
               AppointmentService.appointment_id == appointment.id)
        .order_by(AppointmentService.scheduled_start))).all()
    unresolved = [line.id for line, _, _ in lines if line.status not in {"COMPLETED", "SKIPPED"}]
    if appointment.status != AppointmentStatus.COMPLETED or unresolved:
        raise HTTPException(status_code=409, detail="Complete the visit and resolve all services before checkout")
    existing = (await session.execute(select(Invoice).where(
        Invoice.organization_id == current.organization_id, Invoice.appointment_id == appointment.id,
    ))).scalar_one_or_none()
    if existing is None and not any(line.status == "COMPLETED" for line, _, _ in lines):
        raise HTTPException(status_code=409, detail="This visit has no completed services to invoice")
    branch = (await session.execute(select(Branch).where(
        Branch.id == appointment.branch_id, Branch.organization_id == current.organization_id,
    ))).scalar_one_or_none()
    return {
        "appointment_id": str(appointment.id), "appointment_number": appointment.appointment_number,
        "branch_id": str(appointment.branch_id), "branch_name": branch.name if branch else "Unknown branch",
        "customer_id": str(appointment.customer_id),
        "customer_name": (customer.display_name or f"{customer.first_name} {customer.last_name or ''}").strip() if customer else "Unknown customer",
        "already_invoiced": existing is not None,
        "invoice_id": str(existing.id) if existing else None,
        "invoice_number": existing.invoice_number if existing else None,
        "services": [{
            "appointment_service_id": str(line.id), "branch_service_id": str(line.branch_service_id),
            "service_name": service.name, "quantity": line.quantity,
            "unit_price": str(line.unit_price), "status": line.status,
        } for line, _, service in lines if line.status == "COMPLETED"],
    }


@router.get("/invoices")
async def list_invoices(branch_id: UUID | None = None, from_date: date | None = None, to_date: date | None = None,
                        limit: int = Query(default=100, ge=1, le=200), current: CurrentUserContext = Depends(get_current_user_context),
                        session: AsyncSession = Depends(get_db_session)):
    branch_ids = await accessible_branch_ids(session, current, "BILLING_VIEW")
    if branch_id:
        await ensure_branch_permission(session, current, "BILLING_VIEW", branch_id)
        branch_ids = [branch_id]
    if not branch_ids:
        return []
    query = select(Invoice).where(Invoice.organization_id == current.organization_id, Invoice.branch_id.in_(branch_ids)).order_by(Invoice.created_at.desc()).limit(limit)
    if from_date:
        query = query.where(Invoice.created_at >= datetime.combine(from_date, time.min, timezone.utc))
    if to_date:
        query = query.where(Invoice.created_at < datetime.combine(to_date + timedelta(days=1), time.min, timezone.utc))
    invoices = (await session.execute(query)).scalars().all()
    if not invoices:
        return []
    ids = [invoice.id for invoice in invoices]
    lines = (await session.execute(select(InvoiceLine).where(InvoiceLine.organization_id == current.organization_id, InvoiceLine.invoice_id.in_(ids)).order_by(InvoiceLine.id))).scalars().all()
    payments = (await session.execute(select(InvoicePayment).where(InvoicePayment.organization_id == current.organization_id, InvoicePayment.invoice_id.in_(ids)).order_by(InvoicePayment.received_at))).scalars().all()
    customers = {c.id: c for c in (await session.execute(select(Customer).where(Customer.organization_id == current.organization_id, Customer.id.in_([i.customer_id for i in invoices if i.customer_id])))).scalars().all()} if any(i.customer_id for i in invoices) else {}
    return [_invoice_out(i, [line for line in lines if line.invoice_id == i.id], [p for p in payments if p.invoice_id == i.id],
                         (customers[i.customer_id].display_name or f"{customers[i.customer_id].first_name} {customers[i.customer_id].last_name or ''}".strip()) if i.customer_id in customers else None) for i in invoices]


@router.post("/invoices", status_code=status.HTTP_201_CREATED)
async def create_invoice(request: InvoiceCreate, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "BILLING_CREATE", request.branch_id)
    branch = (await session.execute(select(Branch).where(Branch.id == request.branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))).scalar_one_or_none()
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    request_hash = None
    if request.idempotency_key is not None:
        lock_key = request.idempotency_key.int & ((1 << 63) - 1)
        await session.execute(select(func.pg_advisory_xact_lock(lock_key)))
        canonical = json.dumps(request.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        request_hash = sha256(canonical.encode("utf-8")).hexdigest()
        existing = (await session.execute(select(Invoice).where(
            Invoice.organization_id == current.organization_id,
            Invoice.idempotency_key == request.idempotency_key,
        ))).scalar_one_or_none()
        if existing is not None:
            if existing.request_hash != request_hash:
                await session.rollback()
                raise HTTPException(status_code=409, detail="Idempotency key was already used for a different invoice")
            result = await _invoice_details(session, existing)
            await session.rollback()
            return result

    customer = None
    if request.customer_id:
        customer = (await session.execute(select(Customer).where(Customer.id == request.customer_id, Customer.organization_id == current.organization_id))).scalar_one_or_none()
        if not customer or (request.appointment_id is None and customer.status != "ACTIVE"):
            raise HTTPException(status_code=422, detail="Select an active customer in this organization")
    if request.carry_forward_balance or request.deposit_amount > 0:
        if request.customer_id is None:
            raise HTTPException(status_code=422, detail="Select a customer to carry a balance or apply a deposit")
        customer = (await session.execute(select(Customer).where(
            Customer.id == request.customer_id, Customer.organization_id == current.organization_id,
            Customer.status == "ACTIVE",
        ).with_for_update())).scalar_one_or_none()
        if customer is None:
            raise HTTPException(status_code=422, detail="Select an active customer in this organization")

    appointment_service_map: dict[UUID, AppointmentService] = {}
    if request.appointment_id is not None:
        await ensure_branch_permission(session, current, "APPOINTMENT_VIEW", request.branch_id)
        appointment = (await session.execute(select(Appointment).where(
            Appointment.id == request.appointment_id,
            Appointment.organization_id == current.organization_id,
            Appointment.branch_id == request.branch_id,
        ).with_for_update())).scalar_one_or_none()
        if appointment is None:
            raise HTTPException(status_code=422, detail="Appointment is unavailable for this branch")
        if appointment.status != AppointmentStatus.COMPLETED or (request.customer_id and request.customer_id != appointment.customer_id):
            raise HTTPException(status_code=409, detail="Appointment is not ready for checkout or its customer does not match")
        existing_invoice = (await session.execute(select(Invoice.id).where(
            Invoice.organization_id == current.organization_id,
            Invoice.appointment_id == appointment.id,
        ))).scalar_one_or_none()
        if existing_invoice is not None:
            raise HTTPException(status_code=409, detail="This appointment has already been invoiced")
        appointment_services = (await session.execute(select(AppointmentService).where(
            AppointmentService.organization_id == current.organization_id,
            AppointmentService.appointment_id == appointment.id,
        ).with_for_update())).scalars().all()
        if any(line.status not in {"COMPLETED", "SKIPPED"} for line in appointment_services):
            raise HTTPException(status_code=409, detail="Resolve all appointment services before checkout")
        appointment_service_map = {line.id: line for line in appointment_services if line.status == "COMPLETED"}
        requested_appointment_service_ids = {line.appointment_service_id for line in request.lines}
        if requested_appointment_service_ids != set(appointment_service_map):
            raise HTTPException(status_code=422, detail="Checkout must include every completed service exactly once")
        if request.customer_id is None:
            request.customer_id = appointment.customer_id

    service_ids = [line.branch_service_id for line in request.lines]
    rows = (await session.execute(select(BranchService, Service).join(Service, (Service.id == BranchService.service_id) & (Service.organization_id == BranchService.organization_id)).where(BranchService.organization_id == current.organization_id, BranchService.branch_id == request.branch_id, BranchService.id.in_(service_ids)))).all()
    service_map = {bs.id: (bs, svc) for bs, svc in rows}
    if len(service_map) != len(set(service_ids)):
        raise HTTPException(status_code=422, detail="One or more selected services are inactive or unavailable at this branch")
    if request.appointment_id is None and any(not branch_service.status or service.status != "ACTIVE" for branch_service, service in service_map.values()):
        raise HTTPException(status_code=422, detail="One or more selected services are inactive or unavailable at this branch")

    product_map = {}
    if request.product_lines:
        await ensure_branch_permission(session, current, "PRODUCT_SELL", request.branch_id)
        product_ids = [line.product_id for line in request.product_lines]
        product_rows = (await session.execute(
            select(Product, BranchProductPrice)
            .join(BranchProductPrice, (BranchProductPrice.product_id == Product.id) & (BranchProductPrice.organization_id == Product.organization_id) & (BranchProductPrice.branch_id == request.branch_id) & (BranchProductPrice.status == "ACTIVE"))
            .where(Product.id.in_(product_ids), Product.organization_id == current.organization_id, Product.product_type == "RETAIL", Product.status == "ACTIVE")
            .with_for_update(of=BranchProductPrice)
        )).all()
        product_map = {product.id: (product, price) for product, price in product_rows}
        if len(product_map) != len(product_ids):
            raise HTTPException(status_code=422, detail="One or more products are inactive, unavailable, or not priced at this branch")

    source_balance_invoices: list[Invoice] = []
    balance_carried = Decimal("0.00")
    if request.carry_forward_balance:
        source_balance_invoices = (await session.execute(select(Invoice).where(
            Invoice.organization_id == current.organization_id, Invoice.branch_id == request.branch_id,
            Invoice.customer_id == request.customer_id,
            Invoice.total_amount > Invoice.paid_amount + Invoice.transferred_amount,
        ).order_by(Invoice.created_at, Invoice.id).with_for_update())).scalars().all()
        balance_carried = sum((row.total_amount - row.paid_amount - row.transferred_amount for row in source_balance_invoices), Decimal("0.00")).quantize(CENT)
        if balance_carried <= 0:
            raise HTTPException(status_code=422, detail="There is no outstanding customer balance to add to this bill")
    deposit_balance = Decimal("0.00")
    if request.deposit_amount > 0:
        deposit_balance = (await session.scalar(select(func.coalesce(func.sum(CustomerDepositTransaction.amount), 0)).where(
            CustomerDepositTransaction.organization_id == current.organization_id,
            CustomerDepositTransaction.branch_id == request.branch_id,
            CustomerDepositTransaction.customer_id == request.customer_id,
        )) or Decimal("0.00")).quantize(CENT)
        if request.deposit_amount > deposit_balance:
            raise HTTPException(status_code=422, detail="Deposit applied cannot exceed the available customer deposit")

    line_values = []
    subtotal = Decimal("0.00")
    line_discounts = Decimal("0.00")
    employee_ids = {line.employee_id for line in request.lines if line.employee_id}
    if employee_ids:
        eligible = set((await session.execute(
            select(Employee.id).join(EmployeeBranchAssignment, (EmployeeBranchAssignment.employee_id == Employee.id) & (EmployeeBranchAssignment.organization_id == Employee.organization_id))
            .where(Employee.organization_id == current.organization_id, Employee.id.in_(employee_ids), Employee.status == "ACTIVE",
                   EmployeeBranchAssignment.branch_id == request.branch_id, EmployeeBranchAssignment.status == "ACTIVE",
                   EmployeeBranchAssignment.from_date <= date.today(),
                   (EmployeeBranchAssignment.to_date.is_(None) | (EmployeeBranchAssignment.to_date >= date.today())))
        )).scalars().all())
        if eligible != employee_ids:
            raise HTTPException(status_code=422, detail="Assigned staff must be active and assigned to this branch")
    for line in request.lines:
        branch_service, service = service_map[line.branch_service_id]
        source_service = appointment_service_map.get(line.appointment_service_id) if line.appointment_service_id else None
        if source_service is not None and source_service.branch_service_id != branch_service.id:
            raise HTTPException(status_code=422, detail="Appointment service does not match the selected branch service")
        unit_price = Decimal(source_service.unit_price if source_service else (line.unit_price if line.unit_price is not None else branch_service.price)).quantize(CENT, rounding=ROUND_HALF_UP)
        gross = (unit_price * line.quantity).quantize(CENT, rounding=ROUND_HALF_UP)
        line_discount = calculate_discount(gross, line.discount_type, line.discount_value)
        line_total = gross - line_discount
        subtotal += gross
        line_discounts += line_discount
        line_values.append(("SERVICE", line.branch_service_id, None, line.appointment_service_id, service.name, line.quantity, unit_price, line.discount_type, line.discount_value, line_discount, line_total, line.employee_id, line.notes.strip() if line.notes else None))
    for line in request.product_lines:
        product, branch_price = product_map[line.product_id]
        unit_price = Decimal(line.unit_price if line.unit_price is not None else branch_price.price).quantize(CENT, rounding=ROUND_HALF_UP)
        gross = (unit_price * line.quantity).quantize(CENT, rounding=ROUND_HALF_UP)
        line_discount = calculate_discount(gross, line.discount_type, line.discount_value)
        line_total = gross - line_discount
        subtotal += gross
        line_discounts += line_discount
        line_values.append(("PRODUCT", None, product.id, None, product.name, line.quantity, unit_price, line.discount_type, line.discount_value, line_discount, line_total, None, line.notes.strip() if line.notes else None))

    subtotal = subtotal.quantize(CENT, rounding=ROUND_HALF_UP)
    bill_discount, discount_amount, tax_amount, total_amount = calculate_invoice_totals(
        subtotal, line_discounts, request.discount_type, request.discount_value,
        request.tax_rate_percent,
    )
    total_amount += balance_carried
    paid = (sum((payment.amount for payment in request.payments), Decimal("0.00")) + request.deposit_amount).quantize(CENT, rounding=ROUND_HALF_UP)
    if paid > total_amount:
        raise HTTPException(status_code=422, detail="Payment cannot exceed the invoice total")

    stock_balances = {}
    if request.product_lines:
        requested_quantities = {line.product_id: Decimal(line.quantity) for line in request.product_lines}
        for product_id in sorted(requested_quantities, key=lambda value: value.hex):
            await session.execute(insert(BranchProductBalance).values(
                organization_id=current.organization_id, branch_id=request.branch_id,
                product_id=product_id, quantity_on_hand=Decimal("0"),
            ).on_conflict_do_nothing(constraint="uq_branch_product_balances_scope"))
            stock_balances[product_id] = (await session.execute(select(BranchProductBalance).where(
                BranchProductBalance.organization_id == current.organization_id,
                BranchProductBalance.branch_id == request.branch_id,
                BranchProductBalance.product_id == product_id,
            ).with_for_update())).scalar_one()
            if stock_balances[product_id].quantity_on_hand < requested_quantities[product_id]:
                await session.rollback()
                raise HTTPException(status_code=409, detail=f"Insufficient stock for {product_map[product_id][0].name}")

    invoice_id = uuid4()
    invoice_number = f"BILL-{datetime.now(timezone.utc):%Y%m%d}-{invoice_id.hex[:8].upper()}"
    invoice = Invoice(id=invoice_id, organization_id=current.organization_id, branch_id=request.branch_id, customer_id=request.customer_id,
                      invoice_number=invoice_number, currency_code=branch.currency_code, subtotal=subtotal,
                      discount_type=request.discount_type, discount_value=request.discount_value.quantize(CENT),
                      discount_amount=discount_amount, tax_rate_percent=request.tax_rate_percent.quantize(CENT),
                      tax_amount=tax_amount, balance_carried_amount=balance_carried,
                      transferred_amount=Decimal("0.00"), total_amount=total_amount,
                      paid_amount=paid, status="PAID" if paid == total_amount else "PARTIALLY_PAID" if paid > 0 else "UNPAID",
                      notes=request.notes.strip() if request.notes else None, created_by_user_id=current.user_id,
                      idempotency_key=request.idempotency_key, request_hash=request_hash, appointment_id=request.appointment_id)
    session.add(invoice)
    for source_invoice in source_balance_invoices:
        transfer_amount = (source_invoice.total_amount - source_invoice.paid_amount - source_invoice.transferred_amount).quantize(CENT)
        if transfer_amount <= 0:
            continue
        source_invoice.transferred_amount += transfer_amount
        _refresh_invoice_status(source_invoice)
        session.add(InvoiceBalanceTransfer(
            organization_id=current.organization_id, branch_id=request.branch_id,
            source_invoice_id=source_invoice.id, target_invoice_id=invoice_id,
            amount=transfer_amount, created_by_user_id=current.user_id,
        ))
    for item_type, branch_service_id, product_id, appointment_service_id, item_name, quantity, unit_price, discount_type, discount_value, discount_amount_line, line_total, employee_id, line_notes in line_values:
        session.add(InvoiceLine(organization_id=current.organization_id, invoice_id=invoice_id, branch_id=request.branch_id,
                                branch_service_id=branch_service_id, product_id=product_id, appointment_service_id=appointment_service_id, service_name=item_name,
                                quantity=quantity, unit_price=unit_price, discount_type=discount_type, discount_value=discount_value.quantize(CENT),
                                discount_amount=discount_amount_line, employee_id=employee_id, notes=line_notes, line_total=line_total))
    for payment in request.payments:
        session.add(InvoicePayment(organization_id=current.organization_id, invoice_id=invoice_id, amount=payment.amount.quantize(CENT),
                                   method=payment.method, reference=payment.reference.strip() if payment.reference else None, received_by_user_id=current.user_id))
    if request.deposit_amount > 0:
        session.add(InvoicePayment(organization_id=current.organization_id, invoice_id=invoice_id,
                                   amount=request.deposit_amount.quantize(CENT), method="DEPOSIT",
                                   reference="Customer deposit applied", received_by_user_id=current.user_id))
        session.add(CustomerDepositTransaction(
            organization_id=current.organization_id, branch_id=request.branch_id,
            customer_id=request.customer_id, invoice_id=invoice_id, transaction_type="APPLY",
            amount=-request.deposit_amount.quantize(CENT), reason=f"Applied to invoice {invoice_number}",
            created_by_user_id=current.user_id,
        ))
    if request.product_lines:
        for line in request.product_lines:
            balance = stock_balances[line.product_id]
            after = balance.quantity_on_hand - Decimal(line.quantity)
            balance.quantity_on_hand = after
            session.add(InventoryMovement(
                organization_id=current.organization_id, branch_id=request.branch_id,
                product_id=line.product_id, movement_type="RETAIL_SALE", quantity_delta=-Decimal(line.quantity),
                quantity_after=after, reason=f"Retail sale on invoice {invoice_number}", reference=f"INVOICE:{invoice_id}",
                idempotency_key=uuid5(request.idempotency_key, f"retail-sale:{line.product_id}"), actor_user_id=current.user_id,
            ))
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Could not save this invoice. Refresh and try again.") from exc
    await session.refresh(invoice)
    return await _invoice_details(session, invoice)


@router.post("/invoices/{invoice_id}/payments", status_code=status.HTTP_201_CREATED)
async def add_invoice_payment(invoice_id: UUID, request: PaymentIn, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    invoice = (await session.execute(select(Invoice).where(Invoice.id == invoice_id, Invoice.organization_id == current.organization_id).with_for_update())).scalar_one_or_none()
    if invoice is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    await ensure_branch_permission(session, current, "BILLING_CREATE", invoice.branch_id)
    amount = request.amount.quantize(CENT, rounding=ROUND_HALF_UP)
    balance = invoice.total_amount - invoice.paid_amount - invoice.transferred_amount
    if amount <= 0 or amount > balance:
        raise HTTPException(status_code=422, detail="Payment must be greater than zero and no more than the balance due")
    payment = InvoicePayment(organization_id=current.organization_id, invoice_id=invoice.id, amount=amount, method=request.method,
                            reference=request.reference.strip() if request.reference else None, received_by_user_id=current.user_id)
    invoice.paid_amount += amount
    _refresh_invoice_status(invoice)
    session.add(payment)
    await session.commit()
    await session.refresh(payment)
    return {"id": str(payment.id), "amount": str(payment.amount), "method": payment.method, "reference": payment.reference,
            "received_at": payment.received_at.isoformat() if payment.received_at else None,
            "paid_amount": str(invoice.paid_amount), "balance_due": str(invoice.total_amount - invoice.paid_amount - invoice.transferred_amount), "status": invoice.status}
