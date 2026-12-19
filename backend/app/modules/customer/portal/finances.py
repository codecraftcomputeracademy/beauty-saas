"""Allowlisted, customer-owned financial visibility. Payments remain at the salon."""
from datetime import datetime, timezone
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from app.core.dependencies import get_db_session
from app.modules.organization.models.branch import Branch
from app.modules.billing.models.invoice import Invoice, InvoiceLine, InvoicePayment, CustomerDepositTransaction, InvoiceBalanceTransfer
from app.modules.billing.models.financial_controls import InvoiceCredit, PaymentReturn
from app.modules.membership.models.account import BenefitAccount
from app.modules.membership.services.contract_state import account_state
from .dependencies import current_customer

router = APIRouter(prefix="/portal", tags=["Customer financial records"])


def invoice_document(row, branch):
    return {"id": str(row.id), "invoice_number": row.invoice_number, "branch_name": branch.name,
        "timezone": branch.timezone, "currency_code": row.currency_code, "customer_name": row.customer_name_snapshot,
        "created_at": row.created_at.isoformat(), "status": row.status,
        **{key: str(getattr(row, key)) for key in ("subtotal", "prepaid_amount", "discount_amount", "tax_amount",
            "balance_carried_amount", "transferred_amount", "total_amount", "credited_amount", "paid_amount")},
        "balance_due": str(row.total_amount - row.paid_amount - row.transferred_amount - row.credited_amount)}


@router.get("/invoices")
async def invoices(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=50),
    current=Depends(current_customer), session=Depends(get_db_session)):
    query = select(Invoice, Branch).join(Branch, (Branch.id == Invoice.branch_id) &
        (Branch.organization_id == Invoice.organization_id)).where(Invoice.organization_id == current.organization_id,
        Invoice.customer_id == current.customer_id)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(Invoice.created_at.desc(), Invoice.id).offset(offset).limit(limit))).all()
    return {"total": total, "items": [invoice_document(row, branch) for row, branch in rows]}


@router.get("/invoices/{invoice_id}")
async def invoice(invoice_id: UUID, current=Depends(current_customer), session=Depends(get_db_session)):
    pair = (await session.execute(select(Invoice, Branch).join(Branch,
        (Branch.id == Invoice.branch_id) & (Branch.organization_id == Invoice.organization_id)).where(
        Invoice.id == invoice_id, Invoice.organization_id == current.organization_id, Invoice.customer_id == current.customer_id
    ).with_for_update(read=True, of=Invoice))).first()
    if pair is None: raise HTTPException(404, "Invoice not found")
    row, branch = pair
    result = invoice_document(row, branch)
    lines = list(await session.scalars(select(InvoiceLine).where(InvoiceLine.organization_id == current.organization_id,
        InvoiceLine.invoice_id == row.id).order_by(InvoiceLine.id)))
    result["lines"] = [{"description": line.service_name, "quantity": line.quantity,
        **{key: str(getattr(line, key)) for key in ("unit_price", "discount_amount", "prepaid_amount", "line_total")}} for line in lines]
    payments = list(await session.scalars(select(InvoicePayment).where(InvoicePayment.organization_id == current.organization_id,
        InvoicePayment.invoice_id == row.id).order_by(InvoicePayment.received_at, InvoicePayment.id)))
    result["payments"] = [{"amount": str(payment.amount), "method": payment.method,
        "received_at": payment.received_at.isoformat()} for payment in payments]
    credits = list(await session.scalars(select(InvoiceCredit).where(InvoiceCredit.organization_id == current.organization_id,
        InvoiceCredit.invoice_id == row.id).order_by(InvoiceCredit.created_at, InvoiceCredit.id)))
    result["credits"] = [{"kind": item.kind, "amount": str(item.amount), "tax_amount": str(item.tax_amount),
        "created_at": item.created_at.isoformat()} for item in credits]
    returns = list(await session.scalars(select(PaymentReturn).where(PaymentReturn.organization_id == current.organization_id,
        PaymentReturn.invoice_id == row.id).order_by(PaymentReturn.created_at, PaymentReturn.id)))
    result["payment_returns"] = [{"amount": str(item.amount), "method": item.method,
        "created_at": item.created_at.isoformat()} for item in returns]
    # Show where a carried balance went without exposing a different customer's bill.
    transfers = (await session.execute(select(InvoiceBalanceTransfer.amount, Invoice.id, Invoice.invoice_number)
        .join(Invoice, (Invoice.id == InvoiceBalanceTransfer.target_invoice_id) & (Invoice.organization_id == InvoiceBalanceTransfer.organization_id))
        .where(InvoiceBalanceTransfer.organization_id == current.organization_id, InvoiceBalanceTransfer.source_invoice_id == row.id,
            Invoice.customer_id == current.customer_id))).all()
    result["transfers"] = [{"amount": str(amount), "invoice_id": str(id), "invoice_number": number} for amount, id, number in transfers]
    result["payment_mode"] = "AT_SALON"
    return result


@router.get("/balances")
async def balances(current=Depends(current_customer), session=Depends(get_db_session)):
    debt = Invoice.total_amount - Invoice.paid_amount - Invoice.transferred_amount - Invoice.credited_amount
    outstanding = (await session.execute(select(Invoice.branch_id, Invoice.currency_code, func.sum(debt)).where(
        Invoice.organization_id == current.organization_id, Invoice.customer_id == current.customer_id
    ).group_by(Invoice.branch_id, Invoice.currency_code))).all()
    currency = func.coalesce(CustomerDepositTransaction.currency_code, Branch.currency_code)
    deposits = (await session.execute(select(CustomerDepositTransaction.branch_id, currency, func.sum(CustomerDepositTransaction.amount))
        .join(Branch, (Branch.id == CustomerDepositTransaction.branch_id) & (Branch.organization_id == CustomerDepositTransaction.organization_id))
        .where(CustomerDepositTransaction.organization_id == current.organization_id, CustomerDepositTransaction.customer_id == current.customer_id)
        .group_by(CustomerDepositTransaction.branch_id, currency))).all()
    buckets = {}
    for name, rows in (("outstanding", outstanding), ("deposit", deposits)):
        for branch_id, code, amount in rows:
            bucket = buckets.setdefault((branch_id, code), {"outstanding": "0.00", "deposit": "0.00"})
            bucket[name] = str(amount)
    names = dict((await session.execute(select(Branch.id, Branch.name).where(Branch.organization_id == current.organization_id,
        Branch.id.in_({id for id, _ in buckets})))).all())
    return {"payment_mode": "AT_SALON", "items": [{"branch_id": str(id), "branch_name": names[id], "currency_code": code, **values}
        for (id, code), values in sorted(buckets.items(), key=lambda item: (names[item[0][0]], item[0][1]))]}


@router.get("/deposits")
async def deposits(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=50),
    current=Depends(current_customer), session=Depends(get_db_session)):
    query = select(CustomerDepositTransaction, Branch).join(Branch,
        (Branch.id == CustomerDepositTransaction.branch_id) & (Branch.organization_id == CustomerDepositTransaction.organization_id)).where(
        CustomerDepositTransaction.organization_id == current.organization_id, CustomerDepositTransaction.customer_id == current.customer_id)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(CustomerDepositTransaction.created_at.desc(), CustomerDepositTransaction.id).offset(offset).limit(limit))).all()
    return {"total": total, "items": [{"id": str(item.id), "branch_name": branch.name,
        "currency_code": item.currency_code or branch.currency_code, "amount": str(item.amount),
        "transaction_type": item.transaction_type, "method": item.method, "created_at": item.created_at.isoformat()}
        for item, branch in rows]}


@router.get("/benefits")
async def benefits(offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=50),
    current=Depends(current_customer), session=Depends(get_db_session)):
    query = select(BenefitAccount, Invoice).join(Invoice,
        (Invoice.id == BenefitAccount.purchase_invoice_id) & (Invoice.organization_id == BenefitAccount.organization_id)).where(
        BenefitAccount.organization_id == current.organization_id, BenefitAccount.customer_id == current.customer_id,
        Invoice.customer_id == current.customer_id)
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (await session.execute(query.order_by(BenefitAccount.created_at.desc(), BenefitAccount.id).offset(offset).limit(limit))).all()
    names = dict((await session.execute(select(Branch.id, Branch.name).where(Branch.organization_id == current.organization_id))).all())
    items = []
    for account, bill in rows:
        state = await account_state(session, account, bill, datetime.now(timezone.utc))
        definition = account.terms["definition"]
        services = {item["service_id"]: item.get("service_name", "Service") for item in definition["components"]}
        items.append({"id": str(account.id), "plan_name": definition["name"], "kind": account.kind,
            "status": state["status"], "currency_code": account.currency_code,
            "expires_on": state["expires_on"], "paused_until": state["paused_until"],
            "discount_percent": definition["discount_percent"],
            "eligible_branches": [names[UUID(id)] for id in state["eligible_branch_ids"] if UUID(id) in names],
            "components": [{"service_name": services.get(id, "Service"), "remaining_quantity": item["quantity"]}
                for id, item in state["components"].items()]})
    return {"total": total, "items": items}
