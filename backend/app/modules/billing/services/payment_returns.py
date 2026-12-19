"""Shared original-tender returns; caller owns locks and commit."""
from decimal import Decimal
from uuid import UUID, uuid4
from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from app.modules.billing.models import InvoicePayment, CustomerDepositTransaction
from app.modules.billing.models.financial_controls import PaymentReturn
from app.modules.billing.services.invoice_calculations import validate_money

class ReturnAllocation(BaseModel):
    payment_id: UUID
    amount: Decimal = Field(gt=0,max_digits=12,decimal_places=2)
    reference: str | None = Field(default=None,max_length=100)



async def prepare_returns(session,current,invoice,allocations,reason,stamp,credit_id=None):
    prepared=[]
    for allocation in allocations:
        payment=await session.scalar(select(InvoicePayment).where(InvoicePayment.id==allocation.payment_id,
            InvoicePayment.organization_id==current.organization_id,InvoicePayment.invoice_id==invoice.id))
        if payment is None: raise HTTPException(422,"Original payment does not belong to this invoice")
        returned=await session.scalar(select(func.coalesce(func.sum(PaymentReturn.amount),0)).where(
            PaymentReturn.organization_id==current.organization_id,PaymentReturn.payment_id==payment.id))
        if allocation.amount>payment.amount-returned: raise HTTPException(422,"Return exceeds the original payment remaining amount")
        reference=allocation.reference.strip() if allocation.reference else None
        if payment.method not in {"CASH","DEPOSIT"} and not reference:
            raise HTTPException(422,"Enter the refund transaction reference for noncash tender")
        if payment.method=="DEPOSIT" and invoice.customer_id is None:
            raise HTTPException(409,"A deposit return requires its original customer")
        entry=PaymentReturn(id=uuid4(),organization_id=current.organization_id,branch_id=invoice.branch_id,
            invoice_id=invoice.id,payment_id=payment.id,credit_id=credit_id,amount=allocation.amount,
            currency_code=invoice.currency_code,method=payment.method,reference=reference,reason=reason,
            actor_user_id=current.user_id,created_at=stamp)
        prepared.append(entry)
    return prepared


async def save_returns(session,current,invoice,returns,stamp):
    restore=sum((r.amount for r in returns if r.method=="DEPOSIT"),Decimal("0"))
    if restore:
        balance=await session.scalar(select(func.coalesce(func.sum(CustomerDepositTransaction.amount),0)).where(
            CustomerDepositTransaction.organization_id==current.organization_id,
            CustomerDepositTransaction.branch_id==invoice.branch_id,CustomerDepositTransaction.customer_id==invoice.customer_id))
        validate_money(balance+restore)
    for entry in returns:
        session.add(entry)
        if entry.method=="DEPOSIT":
            session.add(CustomerDepositTransaction(organization_id=current.organization_id,branch_id=invoice.branch_id,
                customer_id=invoice.customer_id,invoice_id=invoice.id,transaction_type="RESTORE",amount=entry.amount,
                currency_code=invoice.currency_code,reason=f"Return {entry.id}: {entry.reason}"[:250],
                created_by_user_id=current.user_id,created_at=stamp))


