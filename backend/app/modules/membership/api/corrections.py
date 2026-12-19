"""Original-invoice cancellations and payment corrections for benefit contracts."""
from decimal import Decimal
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, RootModel, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.core.command_intent import fingerprint
from app.modules.authorization.branch_permissions import ensure_branch_permission
from app.modules.billing.api.invoices import _invoice_details, _refresh_invoice_status
from app.modules.billing.models import Invoice, InvoicePayment
from app.modules.billing.models.financial_controls import InvoiceCredit, PaymentReturn
from app.modules.billing.services.financial_commands import finish_command
from app.modules.billing.services.payment_returns import ReturnAllocation, prepare_returns, save_returns
from app.modules.membership.api.accounts import ContractCommand, prepare_command, account_document
from app.modules.membership.models.account import BenefitAccount
from app.modules.membership.services.benefit_calculations import cancellation_quote
from app.modules.membership.services.contract_state import account_state
from app.modules.membership.services.purchases import event

router = APIRouter(prefix="/memberships/accounts", tags=["Customer benefit corrections"])
ZERO = Decimal("0.00")

class CancelIn(ContractCommand):
    quote_hash: str = Field(pattern="^[a-f0-9]{64}$")
    returns: list[ReturnAllocation] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def unique_tenders(self):
        if len({item.payment_id for item in self.returns}) != len(self.returns):
            raise ValueError("Reference each original payment once")
        return self

class PurchasePaymentReverseIn(ContractCommand):
    payment_id: UUID
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    reference: str | None = Field(default=None, max_length=100)

async def authorize_correction(session, current, account_id):
    from app.modules.authorization.services.authorization_service import AuthorizationService
    account = await session.scalar(select(BenefitAccount).where(BenefitAccount.organization_id == current.organization_id,
        BenefitAccount.id == account_id))
    if account is None:
        raise HTTPException(404, "Customer benefit account not found")
    if not await AuthorizationService(session).has_permission(current.organization_id, current.user_id,
            "MEMBERSHIP_CANCEL", branch_id=account.selling_branch_id):
        raise HTTPException(403, "Benefit cancellation authority is required at the selling branch")
    await ensure_branch_permission(session, current, "BILLING_REFUND", account.selling_branch_id)
    return account

def cancellation_document(account, invoice, state):
    validity = account.terms["definition"]["validity_days"]
    remaining = min(validity, max(0, (state["expires_on"] - state["on_date"]).days)) if account.started_on else validity
    values = cancellation_quote(kind=account.kind, sale_total=invoice.total_amount,
        net_paid=invoice.paid_amount, consumed_value=state["consumed_value"], rules=state["rules"],
        original_tax=invoice.tax_amount, credited=invoice.credited_amount, credited_tax=invoice.credited_tax_amount,
        used_benefits=state["member_uses"], duration_days=validity, remaining_days=remaining)
    result = {key: str(value) for key, value in values.items()}
    result.update({"account_id": str(account.id), "revision": account.revision,
        "invoice_id": str(invoice.id), "currency_code": account.currency_code,
        "on_date": state["on_date"].isoformat(), "paid_amount": str(invoice.paid_amount),
        "credited_amount": str(invoice.credited_amount), "consumed_value": str(state["consumed_value"]),
        "status": state["status"]})
    result["quote_hash"] = fingerprint("BENEFIT_CANCELLATION_QUOTE", account.id, RootModel[dict](result))
    return result

@router.get("/{account_id}/cancellation-quote")
async def cancellation_preview(account_id: UUID, current: CurrentUserContext = Depends(get_current_user_context),
                               session: AsyncSession = Depends(get_db_session)):
    account = await authorize_correction(session, current, account_id)
    account = await session.scalar(select(BenefitAccount).where(BenefitAccount.organization_id == current.organization_id,
        BenefitAccount.id == account_id).with_for_update(read=True).execution_options(populate_existing=True))
    if account.status != "OPEN":
        raise HTTPException(409, "This benefit contract is already cancelled")
    invoice = await session.scalar(select(Invoice).where(Invoice.organization_id == current.organization_id,
        Invoice.id == account.purchase_invoice_id).with_for_update(read=True).execution_options(populate_existing=True))
    stamp = await session.scalar(select(func.clock_timestamp()))
    state = await account_state(session, account, invoice, stamp)
    result = cancellation_document(account, invoice, state)
    returned = select(func.coalesce(func.sum(PaymentReturn.amount), 0)).where(
        PaymentReturn.organization_id == InvoicePayment.organization_id, PaymentReturn.payment_id == InvoicePayment.id,
    ).correlate(InvoicePayment).scalar_subquery()
    payments = (await session.execute(select(InvoicePayment, returned).where(
        InvoicePayment.organization_id == current.organization_id, InvoicePayment.invoice_id == invoice.id,
    ).order_by(InvoicePayment.received_at, InvoicePayment.id))).all()
    result["original_payments"] = [{"id": str(payment.id), "method": payment.method,
        "available_amount": str(payment.amount - amount), "reference": payment.reference}
        for payment, amount in payments if payment.amount > amount]
    return result

@router.post("/{account_id}/cancel")
async def cancel_account(account_id: UUID, request: CancelIn,
                         current: CurrentUserContext = Depends(get_current_user_context),
                         session: AsyncSession = Depends(get_db_session)):
    await authorize_correction(session, current, account_id)
    kind = "BENEFIT_CANCELLED"
    account, invoice, stamp, state, digest, replay = await prepare_command(
        session, current, account_id, request, kind, permission="MEMBERSHIP_CANCEL", financial=True)
    if replay is not None:
        return replay
    preview = cancellation_document(account, invoice, state)
    if preview["quote_hash"] != request.quote_hash:
        raise HTTPException(409, "Cancellation amounts changed. Review a fresh quote.")
    credit_amount, tax, refund = (Decimal(preview[key]) for key in ("credit", "tax_credit", "refund"))
    if sum((row.amount for row in request.returns), ZERO) != refund:
        raise HTTPException(422, f"Original-payment returns must total {refund:.2f}")
    credit_id = uuid4() if credit_amount > 0 else None
    returns = await prepare_returns(session, current, invoice, request.returns, request.reason, stamp, credit_id)
    if credit_id is not None:
        session.add(InvoiceCredit(id=credit_id, organization_id=current.organization_id, branch_id=invoice.branch_id,
            invoice_id=invoice.id, kind="CREDIT", amount=credit_amount, tax_amount=tax, currency_code=invoice.currency_code,
            reason=request.reason, stock_returned=False, actor_user_id=current.user_id, created_at=stamp))
        invoice.credited_amount += credit_amount
        invoice.credited_tax_amount += tax
        invoice.paid_amount -= refund
        _refresh_invoice_status(invoice)
        await session.flush()
        await save_returns(session, current, invoice, returns, stamp)
    account.status = "CANCELLED"
    account.revision += 1
    session.add(event(account, current, "CANCELLED", "cancelled", stamp, invoice_id=invoice.id,
        net_value=credit_amount - tax, tax_value=tax, reason=request.reason,
        details={**preview, "credit_id": str(credit_id) if credit_id else None, "account_revision": account.revision}))
    await session.flush()
    result = {"account": await account_document(session, current, account, account.selling_branch_id, stamp),
        "cancellation": preview, "invoice": await _invoice_details(session, invoice)}
    return await finish_command(session, current, account.selling_branch_id, request.idempotency_key,
        kind, digest, result, account.id, request.reason, domain="membership")

@router.post("/{account_id}/reverse-payment")
async def correct_purchase_payment(account_id: UUID, request: PurchasePaymentReverseIn,
                                   current: CurrentUserContext = Depends(get_current_user_context),
                                   session: AsyncSession = Depends(get_db_session)):
    await authorize_correction(session, current, account_id)
    kind = "BENEFIT_PAYMENT_REVERSED"
    account, invoice, stamp, state, digest, replay = await prepare_command(
        session, current, account_id, request, kind, permission="MEMBERSHIP_CANCEL", financial=True)
    if replay is not None:
        return replay
    if request.amount > invoice.paid_amount:
        raise HTTPException(422, "Correction exceeds the invoice's net paid amount")
    after = invoice.paid_amount - request.amount
    if account.kind == "PACKAGE" and state["rules"].package_activation == "PAID_VALUE" and after < state["consumed_value"]:
        raise HTTPException(409, "This correction would leave consumed services unfunded. Review the original service corrections first.")
    returns = await prepare_returns(session, current, invoice,
        [ReturnAllocation(payment_id=request.payment_id, amount=request.amount, reference=request.reference)],
        request.reason, stamp)
    invoice.paid_amount = after
    _refresh_invoice_status(invoice)
    account.revision += 1
    await save_returns(session, current, invoice, returns, stamp)
    await session.flush()
    result = {"account": await account_document(session, current, account, account.selling_branch_id, stamp),
        "payment_return_id": str(returns[0].id), "invoice": await _invoice_details(session, invoice)}
    return await finish_command(session, current, account.selling_branch_id, request.idempotency_key,
        kind, digest, result, returns[0].id, request.reason, domain="membership")
