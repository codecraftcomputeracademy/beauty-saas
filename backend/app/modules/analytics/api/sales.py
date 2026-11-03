from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.billing.models import Invoice, InvoicePayment
from app.modules.organization.models.branch import Branch
from app.modules.scheduling.api.appointment_permissions import (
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
                func.coalesce(func.sum(Invoice.total_amount - Invoice.paid_amount - Invoice.transferred_amount), 0),
                func.coalesce(func.sum(Invoice.discount_amount), 0),
                func.coalesce(func.sum(Invoice.tax_amount), 0),
                func.coalesce(func.sum(Invoice.subtotal - Invoice.discount_amount), 0),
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
            select(func.coalesce(func.sum(Invoice.total_amount - Invoice.paid_amount - Invoice.transferred_amount), 0)).where(
                Invoice.organization_id == current.organization_id,
                Invoice.branch_id == branch.id,
                Invoice.paid_amount + Invoice.transferred_amount < Invoice.total_amount,
            )
        )

        results.append({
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
            "daily_sales": [
                {"business_date": business_date.isoformat(), "invoice_count": int(count), "invoiced_total": _decimal_text(amount),
                 "discounts_applied": _decimal_text(discounts), "taxes_charged": _decimal_text(taxes)}
                for business_date, count, amount, discounts, taxes in daily_rows
            ],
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
            "Invoiced totals include applied discounts and tax, exclude balances transferred from earlier invoices; net sales exclude tax. Refunds and chargebacks are not yet included.",
            "Payments received reflect recorded tender only; payment-provider settlement is not integrated.",
            "Outstanding balance is current and includes all open invoices, regardless of the selected date range.",
        ],
    }
