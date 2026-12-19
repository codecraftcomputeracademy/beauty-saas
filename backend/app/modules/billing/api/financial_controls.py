from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4, uuid5
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator, model_serializer
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.authorization.branch_permissions import ensure_branch_permission
from app.modules.membership.services.purchases import lock_purchase_account
from app.modules.membership.services.redemption import lock_invoice_benefits, restore_invoice_benefits
from app.modules.billing.models import Invoice, InvoicePayment, InvoiceLine, CustomerDepositTransaction
from app.modules.billing.models.financial_controls import InvoiceCredit, PaymentReturn, BranchBillingSettings, BillingDayClose
from app.modules.billing.api.invoices import _invoice_details, _refresh_invoice_status
from app.modules.billing.services.financial_commands import begin_command, finish_command
from app.modules.billing.services.credit_calculations import calculate_credit
from app.modules.billing.services.payment_returns import ReturnAllocation, prepare_returns, save_returns
from app.modules.billing.services.invoice_calculations import CENT, validate_money
from app.modules.billing.services.business_day import billing_settings, lock_financial_branch, open_posting, branch_zone
from app.modules.billing.services.reconciliation import reconciliation_snapshot, TENDERS
from app.modules.organization.models.branch import Branch
from app.modules.customer.models.customer import Customer
from app.modules.inventory.models import BranchProductBalance, InventoryMovement
from app.modules.inventory.services.commands import checked_quantity

router=APIRouter(prefix="/billing",tags=["Financial controls"])
Money=Decimal


class ReasonedCommand(BaseModel):
    idempotency_key: UUID
    reason: str = Field(min_length=3,max_length=250)

    @model_validator(mode="after")
    def meaningful_reason(self):
        self.reason=self.reason.strip()
        if len(self.reason)<3: raise ValueError("Enter a meaningful reason")
        return self


class CreditIn(ReasonedCommand):
    kind: str = Field(default="CREDIT",pattern="^(CREDIT|VOID)$")
    amount: Money = Field(gt=0,max_digits=12,decimal_places=2)
    returns: list[ReturnAllocation] = Field(default_factory=list,max_length=100)
    return_all_retail: bool = False
    restore_benefits: bool = False

    @model_serializer(mode="wrap")
    def retain_legacy_intent(self, handler):
        result = handler(self)
        if not self.restore_benefits:
            result.pop("restore_benefits", None)
        return result

    @model_validator(mode="after")
    def unique_returns(self):
        if len({p.payment_id for p in self.returns})!=len(self.returns):
            raise ValueError("Reference each original payment once")
        return self


class ReversePaymentIn(ReasonedCommand):
    amount: Money = Field(gt=0,max_digits=12,decimal_places=2)
    reference: str | None = Field(default=None,max_length=100)


class PolicyIn(BaseModel):
    idempotency_key: UUID
    default_tax_rate_percent: Money = Field(ge=0,le=100,max_digits=5,decimal_places=2)
    allow_credit_sales: bool


class CloseIn(BaseModel):
    idempotency_key: UUID
    preview_fingerprint: str = Field(min_length=64,max_length=64)
    opening_float: Money = Field(ge=0,max_digits=12,decimal_places=2)
    counted: dict[str,Money]
    reason: str | None = Field(default=None,max_length=250)

    @model_validator(mode="after")
    def tender_counts(self):
        if set(self.counted)!=set(TENDERS): raise ValueError("Provide counted amounts for every tender")
        for value in self.counted.values():
            if not value.is_finite() or abs(value)>Decimal("9999999999.99") or value.quantize(CENT)!=value:
                raise ValueError("Tender counts must use at most two decimals within the supported range")
        if self.counted["CASH"]<0: raise ValueError("Counted cash cannot be negative")
        return self


async def invoice_for_action(session,current,invoice_id):
    invoice=await session.scalar(select(Invoice).where(Invoice.id==invoice_id,Invoice.organization_id==current.organization_id))
    if invoice is None: raise HTTPException(404,"Invoice not found")
    await ensure_branch_permission(session,current,"BILLING_REFUND",invoice.branch_id)
    return invoice


async def lock_invoice_and_wallet(session,current,invoice):
    if invoice.customer_id:
        await session.execute(select(Customer).where(Customer.id==invoice.customer_id,
            Customer.organization_id==current.organization_id).with_for_update(key_share=True))
    await lock_invoice_benefits(session,current.organization_id,invoice.id)
    return await session.scalar(select(Invoice).where(Invoice.id==invoice.id,
        Invoice.organization_id==current.organization_id).with_for_update().execution_options(populate_existing=True))


@router.post("/invoices/{invoice_id}/credits",status_code=201)
async def credit_invoice(invoice_id:UUID,request:CreditIn,current:CurrentUserContext=Depends(get_current_user_context),
                         session:AsyncSession=Depends(get_db_session)):
    invoice=await invoice_for_action(session,current,invoice_id)
    if request.restore_benefits:
        await ensure_branch_permission(session,current,"MEMBERSHIP_CANCEL",invoice.branch_id)
    digest,replay=await begin_command(session,current,invoice.branch_id,request.idempotency_key,"INVOICE_CREDITED",invoice_id,request)
    if replay is not None:return replay
    _,stamp=await open_posting(session,current.organization_id,invoice.branch_id)
    invoice=await lock_invoice_and_wallet(session,current,invoice)
    if await lock_purchase_account(session,current.organization_id,invoice.id) is not None:
        raise HTTPException(409,"Use the customer benefit cancellation workflow to correct a plan purchase")
    if invoice.transferred_amount>0:
        raise HTTPException(409,"This invoice transferred debt to another bill. A transfer-chain correction is required before crediting it.")
    due=invoice.total_amount-invoice.credited_amount-invoice.paid_amount-invoice.transferred_amount
    sale=invoice.total_amount-invoice.balance_carried_amount
    tax,required_return=calculate_credit(sale,invoice.tax_amount,invoice.credited_amount,invoice.credited_tax_amount,due,request.amount)
    if sum((p.amount for p in request.returns),Decimal("0"))!=required_return:
        raise HTTPException(422,f"Original-payment returns must total {required_return:.2f}")
    if request.kind=="VOID" and (invoice.paid_amount or invoice.credited_amount or invoice.balance_carried_amount or request.amount!=sale):
        raise HTTPException(422,"Void requires the full original unpaid bill without carried balances or previous credits")
    products=[]
    if request.return_all_retail:
        await ensure_branch_permission(session,current,"INVENTORY_ADJUST",invoice.branch_id)
        if invoice.credited_amount or request.amount!=sale:
            raise HTTPException(422,"Returning all retail items requires a full original bill credit")
        products=(await session.scalars(select(InvoiceLine).where(InvoiceLine.organization_id==current.organization_id,
            InvoiceLine.invoice_id==invoice.id,InvoiceLine.product_id.is_not(None)).order_by(InvoiceLine.product_id))).all()
        if not products:raise HTTPException(422,"This invoice has no retail products to return")
    credit=InvoiceCredit(id=uuid4(),organization_id=current.organization_id,branch_id=invoice.branch_id,invoice_id=invoice.id,
        kind=request.kind,amount=request.amount,tax_amount=tax,currency_code=invoice.currency_code,
        reason=request.reason,stock_returned=bool(products),actor_user_id=current.user_id,created_at=stamp)
    returns=await prepare_returns(session,current,invoice,request.returns,request.reason,stamp,credit.id)
    invoice.credited_amount+=request.amount
    invoice.credited_tax_amount+=tax
    invoice.paid_amount-=required_return
    _refresh_invoice_status(invoice)
    if request.kind=="VOID":invoice.status="VOID"
    if request.restore_benefits:
        await restore_invoice_benefits(session,current,invoice,stamp,request.reason)
    session.add(credit)
    await session.flush() # credit parent precedes linked returns
    await save_returns(session,current,invoice,returns,stamp)
    for line in products:
        await session.execute(insert(BranchProductBalance).values(organization_id=current.organization_id,
            branch_id=invoice.branch_id,product_id=line.product_id,quantity_on_hand=0).on_conflict_do_nothing(constraint="uq_branch_product_balances_scope"))
        balance=await session.scalar(select(BranchProductBalance).where(BranchProductBalance.organization_id==current.organization_id,
            BranchProductBalance.branch_id==invoice.branch_id,BranchProductBalance.product_id==line.product_id).with_for_update())
        balance.quantity_on_hand = checked_quantity(balance.quantity_on_hand + Decimal(line.quantity))
        session.add(InventoryMovement(organization_id=current.organization_id,branch_id=invoice.branch_id,product_id=line.product_id,
            movement_type="RETAIL_RETURN",quantity_delta=Decimal(line.quantity),quantity_after=balance.quantity_on_hand,
            reason=request.reason,reference=f"CREDIT:{credit.id}",actor_user_id=current.user_id,
            idempotency_key=uuid5(request.idempotency_key,str(line.product_id)),created_at=stamp))
    await session.flush()
    result={"id":str(credit.id),"amount":str(credit.amount),"currency_code":credit.currency_code,"method":request.kind,
        "refund_amount":str(required_return),"tax_credit":str(tax),"benefits_restored":request.restore_benefits,"invoice":await _invoice_details(session,invoice)}
    return await finish_command(session,current,invoice.branch_id,request.idempotency_key,"INVOICE_CREDITED",digest,result,credit.id,request.reason)


@router.post("/invoices/{invoice_id}/restore-benefits",status_code=201)
async def restore_benefits(invoice_id:UUID,request:ReasonedCommand,
        current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    invoice=await invoice_for_action(session,current,invoice_id)
    await ensure_branch_permission(session,current,"MEMBERSHIP_CANCEL",invoice.branch_id)
    digest,replay=await begin_command(session,current,invoice.branch_id,request.idempotency_key,"SERVICE_BENEFITS_RESTORED",invoice_id,request)
    if replay is not None:return replay
    _,stamp=await open_posting(session,current.organization_id,invoice.branch_id)
    invoice=await lock_invoice_and_wallet(session,current,invoice)
    count=await restore_invoice_benefits(session,current,invoice,stamp,request.reason)
    if invoice.total_amount==0:invoice.status="VOID"
    await session.flush()
    result={"benefits_restored":True,"restored_events":count,"invoice":await _invoice_details(session,invoice)}
    return await finish_command(session,current,invoice.branch_id,request.idempotency_key,
        "SERVICE_BENEFITS_RESTORED",digest,result,invoice.id,request.reason)


@router.post("/invoices/{invoice_id}/payments/{payment_id}/reverse",status_code=201)
async def reverse_payment(invoice_id:UUID,payment_id:UUID,request:ReversePaymentIn,
        current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    invoice=await invoice_for_action(session,current,invoice_id)
    digest,replay=await begin_command(session,current,invoice.branch_id,request.idempotency_key,"PAYMENT_REVERSED",payment_id,request)
    if replay is not None:return replay
    _,stamp=await open_posting(session,current.organization_id,invoice.branch_id)
    invoice=await lock_invoice_and_wallet(session,current,invoice)
    if await lock_purchase_account(session,current.organization_id,invoice.id) is not None:
        raise HTTPException(409,"Use the customer benefit correction workflow for purchase payment reversals")
    returns=await prepare_returns(session,current,invoice,[ReturnAllocation(payment_id=payment_id,amount=request.amount,reference=request.reference)],
                                  request.reason,stamp)
    if request.amount>invoice.paid_amount:raise HTTPException(422,"Return exceeds the invoice's net paid amount")
    invoice.paid_amount-=request.amount
    _refresh_invoice_status(invoice)
    await save_returns(session,current,invoice,returns,stamp)
    await session.flush()
    entry=returns[0]
    result={"id":str(entry.id),"amount":str(entry.amount),"currency_code":entry.currency_code,"method":entry.method,
        "reference":entry.reference,"invoice":await _invoice_details(session,invoice)}
    return await finish_command(session,current,invoice.branch_id,request.idempotency_key,"PAYMENT_REVERSED",digest,result,entry.id,request.reason)


@router.post("/deposit-receipts/{receipt_id}/refunds",status_code=201)
async def refund_deposit(receipt_id:UUID,request:ReversePaymentIn,
        current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    source=await session.scalar(select(CustomerDepositTransaction).where(CustomerDepositTransaction.id==receipt_id,
        CustomerDepositTransaction.organization_id==current.organization_id,CustomerDepositTransaction.transaction_type=="RECEIPT"))
    if source is None:raise HTTPException(404,"Tender-backed deposit receipt not found")
    await ensure_branch_permission(session,current,"BILLING_REFUND",source.branch_id)
    digest,replay=await begin_command(session,current,source.branch_id,request.idempotency_key,"DEPOSIT_REFUNDED",receipt_id,request)
    if replay is not None:return replay
    _,stamp=await open_posting(session,current.organization_id,source.branch_id)
    await session.execute(select(Customer).where(Customer.id==source.customer_id,Customer.organization_id==current.organization_id).with_for_update(key_share=True))
    refunded=await session.scalar(select(func.coalesce(func.sum(CustomerDepositTransaction.amount),0)).where(
        CustomerDepositTransaction.organization_id==current.organization_id,CustomerDepositTransaction.source_transaction_id==source.id,
        CustomerDepositTransaction.transaction_type=="REFUND"))
    balance=await session.scalar(select(func.coalesce(func.sum(CustomerDepositTransaction.amount),0)).where(
        CustomerDepositTransaction.organization_id==current.organization_id,CustomerDepositTransaction.branch_id==source.branch_id,
        CustomerDepositTransaction.customer_id==source.customer_id))
    if request.amount>min(source.amount+refunded,balance):raise HTTPException(422,"Refund exceeds the unspent receipt or available deposit")
    reference=request.reference.strip() if request.reference else None
    if source.method!="CASH" and not reference:raise HTTPException(422,"Enter the refund transaction reference")
    entry=CustomerDepositTransaction(organization_id=current.organization_id,branch_id=source.branch_id,
        customer_id=source.customer_id,transaction_type="REFUND",amount=-request.amount,source_transaction_id=source.id,
        currency_code=source.currency_code,method=source.method,reference=reference,reason=request.reason,
        created_by_user_id=current.user_id,created_at=stamp)
    session.add(entry);await session.flush()
    result={"id":str(entry.id),"amount":str(request.amount),"currency_code":entry.currency_code,
        "method":entry.method,"reference":reference,"deposit_balance":str(balance-request.amount)}
    return await finish_command(session,current,source.branch_id,request.idempotency_key,"DEPOSIT_REFUNDED",digest,result,entry.id,request.reason)


@router.get("/branches/{branch_id}/settings")
async def get_billing_settings(branch_id:UUID,current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    await ensure_branch_permission(session,current,"BILLING_POLICY_MANAGE",branch_id)
    return await billing_settings(session,current.organization_id,branch_id)


@router.post("/branches/{branch_id}/settings")
async def save_billing_settings(branch_id:UUID,request:PolicyIn,current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    await ensure_branch_permission(session,current,"BILLING_POLICY_MANAGE",branch_id)
    digest,replay=await begin_command(session,current,branch_id,request.idempotency_key,"BILLING_POLICY_CHANGED",branch_id,request)
    if replay is not None:return replay
    await lock_financial_branch(session,current.organization_id,branch_id,exclusive=True)
    row=await session.get(BranchBillingSettings,(current.organization_id,branch_id))
    if row is None:
        row=BranchBillingSettings(organization_id=current.organization_id,branch_id=branch_id);session.add(row)
    row.default_tax_rate_percent=request.default_tax_rate_percent
    row.allow_credit_sales=request.allow_credit_sales
    await session.flush()
    result=await billing_settings(session,current.organization_id,branch_id)
    return await finish_command(session,current,branch_id,request.idempotency_key,"BILLING_POLICY_CHANGED",digest,result,branch_id)


def close_out(row):
    return {"id":str(row.id),"business_date":row.business_date.isoformat(),"revision":row.revision,
        "currency_code":row.currency_code,"opening_float":str(row.opening_float),"snapshot":row.snapshot,
        "counted":row.counted,"variance":row.variance,"reason":row.reason,"closed_at":row.closed_at.isoformat(),
        "closed_by_user_id":str(row.closed_by_user_id),"reopened_at":row.reopened_at.isoformat() if row.reopened_at else None,
        "reopen_reason":row.reopen_reason}


@router.get("/branches/{branch_id}/reconciliation")
async def preview_reconciliation(branch_id:UUID,business_date:date,
        current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    await ensure_branch_permission(session,current,"BILLING_VIEW",branch_id)
    await lock_financial_branch(session,current.organization_id,branch_id,exclusive=True)
    branch=await session.scalar(select(Branch).where(Branch.id==branch_id,Branch.organization_id==current.organization_id).with_for_update(read=True).execution_options(populate_existing=True))
    snapshot=await reconciliation_snapshot(session,current.organization_id,branch,business_date)
    closes=(await session.scalars(select(BillingDayClose).where(BillingDayClose.organization_id==current.organization_id,
        BillingDayClose.branch_id==branch_id,BillingDayClose.business_date==business_date).order_by(BillingDayClose.revision.desc()))).all()
    return {"snapshot":snapshot,"closes":[close_out(row) for row in closes]}


@router.post("/branches/{branch_id}/close/{business_date}",status_code=201)
async def close_business_day(branch_id:UUID,business_date:date,request:CloseIn,
        current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    await ensure_branch_permission(session,current,"BILLING_CLOSE",branch_id)
    digest,replay=await begin_command(session,current,branch_id,request.idempotency_key,"BILLING_DAY_CLOSED",business_date,request)
    if replay is not None:return replay
    await lock_financial_branch(session,current.organization_id,branch_id,exclusive=True)
    branch=await session.scalar(select(Branch).where(Branch.id==branch_id,Branch.organization_id==current.organization_id).with_for_update(read=True).execution_options(populate_existing=True))
    now=await session.scalar(select(func.clock_timestamp()))
    if business_date>now.astimezone(branch_zone(branch)).date():raise HTTPException(422,"Cannot close a future business day")
    active=await session.scalar(select(BillingDayClose.id).where(BillingDayClose.organization_id==current.organization_id,
        BillingDayClose.branch_id==branch_id,BillingDayClose.business_date==business_date,BillingDayClose.reopened_at.is_(None)))
    if active:raise HTTPException(409,"This day is already closed")
    snapshot=await reconciliation_snapshot(session,current.organization_id,branch,business_date)
    if request.preview_fingerprint!=snapshot["fingerprint"]:raise HTTPException(409,"Activity changed since the preview. Refresh the totals and count again.")
    expected={method:Decimal(snapshot["expected_tenders"][method]) for method in TENDERS}
    expected["CASH"]+=request.opening_float
    variance={method:request.counted[method]-expected[method] for method in TENDERS}
    reason=request.reason.strip() if request.reason else None
    if any(variance.values()) and (not reason or len(reason)<3):raise HTTPException(422,"Explain the closing variance")
    revision=1+(await session.scalar(select(func.coalesce(func.max(BillingDayClose.revision),0)).where(
        BillingDayClose.organization_id==current.organization_id,BillingDayClose.branch_id==branch_id,BillingDayClose.business_date==business_date)))
    row=BillingDayClose(organization_id=current.organization_id,branch_id=branch_id,business_date=business_date,revision=revision,
        currency_code=branch.currency_code,opening_float=request.opening_float,snapshot=snapshot,
        counted={k:format(v,".2f") for k,v in request.counted.items()},variance={k:format(v,".2f") for k,v in variance.items()},
        reason=reason,closed_by_user_id=current.user_id,closed_at=now)
    session.add(row);await session.flush()
    return await finish_command(session,current,branch_id,request.idempotency_key,"BILLING_DAY_CLOSED",digest,close_out(row),row.id,reason)


@router.post("/closes/{close_id}/reopen")
async def reopen_business_day(close_id:UUID,request:ReasonedCommand,
        current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    row=await session.get(BillingDayClose,close_id)
    if row is None or row.organization_id!=current.organization_id:raise HTTPException(404,"Close not found")
    await ensure_branch_permission(session,current,"BILLING_CLOSE",row.branch_id)
    digest,replay=await begin_command(session,current,row.branch_id,request.idempotency_key,"BILLING_DAY_REOPENED",close_id,request)
    if replay is not None:return replay
    await lock_financial_branch(session,current.organization_id,row.branch_id,exclusive=True)
    await session.refresh(row)
    if row.reopened_at:raise HTTPException(409,"This close has already been reopened")
    row.reopened_at=await session.scalar(select(func.clock_timestamp()))
    row.reopened_by_user_id=current.user_id
    row.reopen_reason=request.reason
    return await finish_command(session,current,row.branch_id,request.idempotency_key,"BILLING_DAY_REOPENED",digest,close_out(row),row.id,request.reason)
