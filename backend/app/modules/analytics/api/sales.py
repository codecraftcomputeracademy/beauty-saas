from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.billing.models import Invoice, InvoicePayment, CustomerDepositTransaction
from app.modules.membership.services.reporting import benefit_financial_summary
from app.modules.organization.models.branch import Branch
from app.modules.billing.models.financial_controls import InvoiceCredit, PaymentReturn
from app.modules.authorization.branch_permissions import (
    accessible_branch_ids,
    ensure_branch_permission,
)

router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])


def _decimal_text(value: Decimal | int | None) -> str:
    return str(value or Decimal("0.00"))


@router.get("/sales-revenue")
async def sales_revenue_report(
    from_date: date = Query(),
    to_date: date = Query(),
    branch_id: UUID | None = None,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    if to_date < from_date:
        raise HTTPException(status_code=422, detail="to_date cannot precede from_date")
    if (to_date - from_date).days > 365:
        raise HTTPException(status_code=422, detail="Report range cannot exceed 366 calendar days")

    allowed_branch_ids = await accessible_branch_ids(session, current, "BILLING_VIEW")
    branches_query = select(Branch).where(
        Branch.organization_id == current.organization_id,
        Branch.status == "ACTIVE",
        Branch.id.in_(allowed_branch_ids),
    ).order_by(Branch.name)
    branches = list((await session.execute(branches_query)).scalars().all()) if allowed_branch_ids else []
    if branch_id is not None:
        await ensure_branch_permission(session, current, "BILLING_VIEW", branch_id)
        if branch_id not in {branch.id for branch in branches}:
            raise HTTPException(status_code=404, detail="Branch not found")
        report_branches = [branch for branch in branches if branch.id == branch_id]
    else:
        report_branches = branches

    results = []
    for branch in report_branches:
        try:
            branch_zone = ZoneInfo(branch.timezone or "UTC")
        except (ZoneInfoNotFoundError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=f"Branch {branch.id} has an invalid timezone") from exc

        start_utc = datetime.combine(from_date, time.min, branch_zone).astimezone(timezone.utc)
        end_utc = datetime.combine(to_date + timedelta(days=1), time.min, branch_zone).astimezone(timezone.utc)

        daily_date = func.date(func.timezone(branch.timezone or "UTC", Invoice.created_at)).label("business_date")
        daily_query = (
            select(
                daily_date,
                func.count(Invoice.id),
                func.coalesce(func.sum(Invoice.total_amount - Invoice.balance_carried_amount), 0),
                func.coalesce(func.sum(Invoice.discount_amount), 0),
                func.coalesce(func.sum(Invoice.tax_amount), 0),
            )
            .where(
                Invoice.organization_id == current.organization_id,
                Invoice.branch_id == branch.id,
                Invoice.created_at >= start_utc,
                Invoice.created_at < end_utc,
            )
            .group_by(daily_date)
            .order_by(daily_date)
        )
        daily_rows = (await session.execute(daily_query)).all()

        invoice_totals = await session.execute(
            select(
                func.count(Invoice.id),
                func.coalesce(func.sum(Invoice.total_amount - Invoice.balance_carried_amount), 0),
                func.coalesce(func.sum(Invoice.total_amount - Invoice.paid_amount - Invoice.transferred_amount - Invoice.credited_amount), 0),
                func.coalesce(func.sum(Invoice.discount_amount), 0),
                func.coalesce(func.sum(Invoice.tax_amount), 0),
                func.coalesce(func.sum(Invoice.subtotal - Invoice.prepaid_amount - Invoice.discount_amount), 0),
            ).where(
                Invoice.organization_id == current.organization_id,
                Invoice.branch_id == branch.id,
                Invoice.created_at >= start_utc,
                Invoice.created_at < end_utc,
            )
        )
        invoice_count, invoiced_total, period_balance, discount_total, tax_total, net_sales = invoice_totals.one()

        payment_query = (
            select(
                InvoicePayment.method,
                func.count(InvoicePayment.id),
                func.coalesce(func.sum(InvoicePayment.amount), 0),
            )
            .join(
                Invoice,
                (Invoice.id == InvoicePayment.invoice_id)
                & (Invoice.organization_id == InvoicePayment.organization_id),
            )
            .where(
                InvoicePayment.organization_id == current.organization_id,
                Invoice.branch_id == branch.id,
                InvoicePayment.received_at >= start_utc,
                InvoicePayment.received_at < end_utc,
            )
            .group_by(InvoicePayment.method)
            .order_by(InvoicePayment.method)
        )
        payment_rows = (await session.execute(payment_query)).all()
        outstanding_result = await session.execute(
            select(func.coalesce(func.sum(Invoice.total_amount - Invoice.paid_amount - Invoice.transferred_amount - Invoice.credited_amount), 0)).where(
                Invoice.organization_id == current.organization_id,
                Invoice.branch_id == branch.id,
                Invoice.paid_amount + Invoice.transferred_amount + Invoice.credited_amount < Invoice.total_amount,
            )
        )

        deposit_rows = (await session.execute(select(CustomerDepositTransaction.transaction_type,
                CustomerDepositTransaction.method, func.sum(CustomerDepositTransaction.amount))
            .where(CustomerDepositTransaction.organization_id == current.organization_id,
                   CustomerDepositTransaction.branch_id == branch.id,
                   CustomerDepositTransaction.created_at >= start_utc, CustomerDepositTransaction.created_at < end_utc)
            .group_by(CustomerDepositTransaction.transaction_type, CustomerDepositTransaction.method))).all()
        deposit_receipts = sum((amount for kind, _, amount in deposit_rows if kind == "RECEIPT"), Decimal("0.00"))
        corrections = sum((amount for kind, _, amount in deposit_rows if kind == "ADJUSTMENT"), Decimal("0.00"))
        deposit_liability = await session.scalar(select(func.coalesce(func.sum(CustomerDepositTransaction.amount),0))
            .where(CustomerDepositTransaction.organization_id == current.organization_id, CustomerDepositTransaction.branch_id == branch.id))
        credit_date = func.date(func.timezone(branch.timezone or "UTC",InvoiceCredit.created_at))
        credit_rows = (await session.execute(select(credit_date,func.sum(InvoiceCredit.amount),func.sum(InvoiceCredit.tax_amount))
            .where(InvoiceCredit.organization_id==current.organization_id,InvoiceCredit.branch_id==branch.id,
                InvoiceCredit.created_at>=start_utc,InvoiceCredit.created_at<end_utc).group_by(credit_date))).all()
        credit_total = sum((r[1] for r in credit_rows),Decimal("0.00"))
        credit_tax = sum((r[2] for r in credit_rows),Decimal("0.00"))
        return_rows = (await session.execute(select(PaymentReturn.method,func.sum(PaymentReturn.amount))
            .where(PaymentReturn.organization_id==current.organization_id,PaymentReturn.branch_id==branch.id,
                PaymentReturn.created_at>=start_utc,PaymentReturn.created_at<end_utc).group_by(PaymentReturn.method))).all()
        returned_tender = sum((r[1] for r in return_rows if r[0]!="DEPOSIT"),Decimal("0.00"))
        deposit_refunds = -sum((amount for kind,_,amount in deposit_rows if kind=="REFUND"),Decimal("0.00"))
        daily = {day: {"business_date":day.isoformat(),"invoice_count":int(count),"invoiced_total":_decimal_text(amount),
            "discounts_applied":_decimal_text(discounts),"taxes_charged":_decimal_text(taxes),"credits":"0.00","credit_tax":"0.00"}
            for day,count,amount,discounts,taxes in daily_rows}
        for day,amount,taxes in credit_rows:
            daily.setdefault(day,{"business_date":day.isoformat(),"invoice_count":0,"invoiced_total":"0.00","discounts_applied":"0.00","taxes_charged":"0.00"})
            daily[day].update(credits=_decimal_text(amount),credit_tax=_decimal_text(taxes))
        for row in daily.values():
            row["net_invoiced_total"] = _decimal_text(Decimal(row["invoiced_total"])-Decimal(row["credits"]))
        benefits = await benefit_financial_summary(session,current.organization_id,branch.id,start_utc,end_utc)
        results.append({
            **benefits,
            "credits_issued":_decimal_text(credit_total),"tax_credited":_decimal_text(credit_tax),
            "net_invoiced_total":_decimal_text(invoiced_total-credit_total),
            "net_tax":_decimal_text(tax_total-credit_tax),
            "net_sales_after_credits":_decimal_text(net_sales-credit_total+credit_tax),
            "payment_returns":_decimal_text(returned_tender),"deposit_refunds":_decimal_text(deposit_refunds),
            "returns_by_method":[{"method":method,"amount":_decimal_text(amount)} for method,amount in return_rows],
            "deposit_receipts": _decimal_text(deposit_receipts),
            "deposit_corrections": _decimal_text(corrections),
            "deposit_liability_as_of_now": _decimal_text(deposit_liability),
            "total_recorded_collections": _decimal_text(deposit_receipts - deposit_refunds - returned_tender + sum((r[2] for r in payment_rows if r[0] != "DEPOSIT"), Decimal("0.00"))),
            "deposit_receipts_by_method": [{"method":method,"amount":_decimal_text(amount)} for kind, method, amount in deposit_rows if kind == "RECEIPT"],
            "branch_id": str(branch.id),
            "branch_name": branch.display_name or branch.name,
            "timezone": branch.timezone or "UTC",
            "currency_code": branch.currency_code,
            "invoice_count": int(invoice_count or 0),
            "invoiced_total": _decimal_text(invoiced_total),
            "net_sales_excluding_tax": _decimal_text(net_sales),
            "discounts_applied": _decimal_text(discount_total),
            "taxes_charged": _decimal_text(tax_total),
            "current_balance_on_period_invoices": _decimal_text(period_balance),
            "outstanding_balance_as_of_now": _decimal_text(outstanding_result.scalar_one()),
            "payments_received": _decimal_text(sum((row[2] for row in payment_rows if row[0] != "DEPOSIT"), Decimal("0.00"))),
            "deposits_applied": _decimal_text(sum((row[2] for row in payment_rows if row[0] == "DEPOSIT"), Decimal("0.00"))),
            "payment_count": sum(int(row[1]) for row in payment_rows if row[0] != "DEPOSIT"),
            "payments_by_method": [
                {"method": method, "payment_count": int(count), "amount": _decimal_text(amount)}
                for method, count, amount in payment_rows
            ],
            "daily_sales": [daily[day] for day in sorted(daily)],
        })

    return {
        "from_date": from_date.isoformat(),
        "to_date": to_date.isoformat(),
        "date_basis": "branch_local_business_date",
        "available_branches": [
            {"id": str(branch.id), "name": branch.display_name or branch.name, "currency_code": branch.currency_code}
            for branch in branches
        ],
        "results": results,
        "limitations": [
            "Package delivery uses original purchased allocations at the serving branch and is shown separately from collections. Unused allocation and unspent funding belong to the selling branch, include expired open contracts, and are current operational projections, not statutory revenue recognition.",
            "Invoiced totals include applied discounts and tax, exclude balances transferred from earlier invoices; net sales exclude tax. Credits and returns are reported on their own branch-local posting dates; original invoice totals stay unchanged.",
            "Payments received are gross invoice collections; total recorded collections includes deposit receipts less payment returns and deposit refunds. Deposit applications are not new tender.",
            "Deposit corrections (including legacy adjustments without tender evidence) are not collections. Payment-provider settlement is not integrated.",
            "Outstanding balance is current and includes all open invoices, regardless of the selected date range.",
        ],
    }
