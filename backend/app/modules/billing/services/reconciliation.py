from decimal import Decimal
from hashlib import sha256
import json
from sqlalchemy import select, func
from app.modules.billing.models import Invoice, InvoicePayment, CustomerDepositTransaction
from app.modules.billing.models.financial_controls import InvoiceCredit, PaymentReturn
from app.modules.billing.services.business_day import day_bounds

TENDERS = ("CASH","CARD","UPI","BANK_TRANSFER","OTHER")


async def reconciliation_snapshot(session, organization_id, branch, day):
    start,end=day_bounds(branch,day)
    def scoped(model, stamp):
        return (model.organization_id==organization_id,model.branch_id==branch.id,stamp>=start,stamp<end)
    payments=(await session.execute(select(InvoicePayment.id,InvoicePayment.method,InvoicePayment.amount)
        .join(Invoice,(Invoice.id==InvoicePayment.invoice_id)&(Invoice.organization_id==InvoicePayment.organization_id))
        .where(Invoice.organization_id==organization_id,Invoice.branch_id==branch.id,
               InvoicePayment.received_at>=start,InvoicePayment.received_at<end))).all()
    returns=(await session.execute(select(PaymentReturn.id,PaymentReturn.method,PaymentReturn.amount)
        .where(*scoped(PaymentReturn,PaymentReturn.created_at)))).all()
    deposits=(await session.execute(select(CustomerDepositTransaction.id,CustomerDepositTransaction.transaction_type,
                CustomerDepositTransaction.method,CustomerDepositTransaction.amount)
        .where(*scoped(CustomerDepositTransaction,CustomerDepositTransaction.created_at)))).all()
    credits=(await session.execute(select(InvoiceCredit.id,InvoiceCredit.amount,InvoiceCredit.tax_amount)
        .where(*scoped(InvoiceCredit,InvoiceCredit.created_at)))).all()
    sales=(await session.execute(select(Invoice.id,Invoice.total_amount,Invoice.balance_carried_amount,Invoice.tax_amount)
        .where(*scoped(Invoice,Invoice.created_at)))).all()
    totals={method:Decimal("0.00") for method in TENDERS}
    for _,method,amount in payments:
        if method in totals: totals[method]+=amount
    for _,method,amount in returns:
        if method in totals: totals[method]-=amount
    for _,kind,method,amount in deposits:
        if kind in {"RECEIPT","REFUND"} and method in totals: totals[method]+=amount
    text=lambda value:format(value,".2f")
    result={"branch_id":str(branch.id),"business_date":day.isoformat(),"currency_code":branch.currency_code,
        "timezone":branch.timezone,"expected_tenders":{k:text(v) for k,v in totals.items()},
        "invoice_count":len(sales),"invoiced_sales":text(sum((total-carried for _,total,carried,_ in sales),Decimal("0.00"))),
        "credits":text(sum((amount for _,amount,_ in credits),Decimal("0.00"))),
        "credit_tax":text(sum((tax for _,_,tax in credits),Decimal("0.00"))),
        "payment_returns":text(sum((amount for _,method,amount in returns if method!="DEPOSIT"),Decimal("0.00"))),
        "deposit_receipts":text(sum((amount for _,kind,_,amount in deposits if kind=="RECEIPT"),Decimal("0.00"))),
        "deposit_refunds":text(-sum((amount for _,kind,_,amount in deposits if kind=="REFUND"),Decimal("0.00"))),
        "deposit_corrections":text(sum((amount for _,kind,_,amount in deposits if kind=="ADJUSTMENT"),Decimal("0.00"))),
        "deposits_applied":text(-sum((amount for _,kind,_,amount in deposits if kind=="APPLY"),Decimal("0.00"))),
        "deposits_restored":text(sum((amount for _,kind,_,amount in deposits if kind=="RESTORE"),Decimal("0.00")))}
    # Include identities, so offsetting entries still invalidate an earlier preview.
    identities=sorted(str(row[0]) for rows in (payments,returns,deposits,credits,sales) for row in rows)
    result["fingerprint"]=sha256(json.dumps([result,identities],sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return result
