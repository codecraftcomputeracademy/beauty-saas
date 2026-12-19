"""Read-only contract state derived from frozen terms and posted evidence."""
from datetime import date, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from sqlalchemy import case, func, select
from app.modules.membership.models.account import BenefitEvent
from app.modules.membership.services.benefit_calculations import package_funding, membership_is_funded
from app.modules.membership.services.policies import PolicyValues

ZERO = Decimal("0.00")

def term_state(started_on, validity_days, on_date, pauses, resume_dates, extends_expiry):
    extension = 0
    allowance_used = 0
    paused_until = None
    for pause in pauses:
        start = date.fromisoformat(pause["starts_on"])
        planned = date.fromisoformat(pause["resumes_on"])
        end = min(planned, resume_dates.get(str(pause["id"]), planned))
        if end < start:
            raise HTTPException(409, "Pause history does not reconcile")
        allowance_used += (end - start).days
        if extends_expiry:
            extension += max(0, (min(on_date, end) - start).days)
        if start <= on_date < end:
            paused_until = end
    expires_on = started_on + timedelta(days=validity_days + extension) if started_on else None
    return {"expires_on": expires_on, "paused_until": paused_until, "pause_days_used": allowance_used,
        "extension_days": extension}

def project_state(account, invoice, stamp, *, consumed_value, member_uses, pauses, resume_dates, branch_override=None):
    values = PolicyValues.model_validate(account.terms["policy"]["values"])
    definition = account.terms["definition"]
    on_date = stamp.astimezone(ZoneInfo(account.terms["selling_timezone"])).date()
    term = term_state(account.started_on, definition["validity_days"], on_date, pauses, resume_dates, values.pause_extends_expiry)
    total = Decimal(account.terms["total_amount"])
    available = ZERO
    funding_ok = False
    if not invoice.credited_amount and not invoice.transferred_amount:
        if account.kind == "MEMBERSHIP":
            funding_ok = membership_is_funded(total, invoice.paid_amount, values.membership_full_payment_required)
        else:
            funding = package_funding(total, invoice.paid_amount, consumed_value, values.package_activation)
            funding_ok, available = funding["active"], funding["redeemable_value"]
    if account.status == "CANCELLED":
        status = "CANCELLED"
    elif account.started_on is None:
        status = "PENDING_PAYMENT"
    elif term["expires_on"] <= on_date:
        status = "EXPIRED"
    elif term["paused_until"] is not None:
        status = "PAUSED"
    elif not funding_ok:
        status = "PAYMENT_HOLD"
    else:
        status = "ACTIVE"
    return {
        **term, "status": status, "on_date": on_date, "funding_ok": funding_ok,
        "redeemable_value": available if status == "ACTIVE" else ZERO,
        "consumed_value": consumed_value, "member_uses": member_uses,
        "eligible_branch_ids": branch_override if branch_override is not None else definition["eligible_branch_ids"],
        "rules": values,
    }

async def account_state(session, account, invoice, stamp):
    sign = case((BenefitEvent.event_type.in_(["GRANTED", "RESTORED"]), 1),
                (BenefitEvent.event_type == "REDEEMED", -1), else_=0)
    rows = (await session.execute(select(BenefitEvent.service_id,
        func.sum(BenefitEvent.quantity_delta).label("quantity"),
        func.sum(sign * BenefitEvent.net_value).label("net_value"),
        func.sum(sign * BenefitEvent.tax_value).label("tax_value"),
    ).where(BenefitEvent.organization_id == account.organization_id,
        BenefitEvent.account_id == account.id, BenefitEvent.service_id.is_not(None),
    ).group_by(BenefitEvent.service_id))).all()
    components = {str(row.service_id): {"quantity": int(row.quantity), "net_value": row.net_value,
        "tax_value": row.tax_value} for row in rows}
    if any(row["quantity"] < 0 or row["net_value"] < 0 or row["tax_value"] < 0 for row in components.values()):
        raise HTTPException(409, "Benefit quantity and value history do not reconcile")
    original = sum((Decimal(item["net_value"]) + Decimal(item["tax_value"])
        for item in account.terms["allocations"]), ZERO)
    remaining = sum((item["net_value"] + item["tax_value"] for item in components.values()), ZERO)
    consumed = original - remaining
    if consumed < 0:
        raise HTTPException(409, "Remaining benefit value exceeds the original purchase")
    member_uses = await session.scalar(select(func.coalesce(func.sum(case((BenefitEvent.event_type == "MEMBERSHIP_USED", 1), else_=-1)), 0)).select_from(BenefitEvent).where(
        BenefitEvent.organization_id == account.organization_id, BenefitEvent.account_id == account.id,
        BenefitEvent.event_type.in_(["MEMBERSHIP_USED", "MEMBERSHIP_REVERSED"])))
    lifecycle = (await session.scalars(select(BenefitEvent).where(
        BenefitEvent.organization_id == account.organization_id, BenefitEvent.account_id == account.id,
        BenefitEvent.event_type.in_(["PAUSED", "RESUMED"]),
    ).order_by(BenefitEvent.created_at, BenefitEvent.id))).all()
    pauses = [{"id": str(row.id), **row.details} for row in lifecycle if row.event_type == "PAUSED"]
    resumes = {str(row.source_event_id): date.fromisoformat(row.details["resumes_on"])
        for row in lifecycle if row.event_type == "RESUMED"}
    override = await session.scalar(select(BenefitEvent).where(
        BenefitEvent.organization_id == account.organization_id, BenefitEvent.account_id == account.id,
        BenefitEvent.event_type == "BRANCHES_OVERRIDDEN",
    ).order_by(BenefitEvent.details["account_revision"].as_integer().desc()).limit(1))
    state = project_state(account, invoice, stamp, consumed_value=consumed, member_uses=member_uses,
        pauses=pauses, resume_dates=resumes,
        branch_override=override.details["eligible_branch_ids"] if override else None)
    state["components"] = components
    return state
