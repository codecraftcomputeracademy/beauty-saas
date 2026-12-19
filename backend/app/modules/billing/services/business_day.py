from datetime import datetime, time, timedelta, timezone
from hashlib import sha256
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import HTTPException
from sqlalchemy import select, func
from app.modules.organization.models.branch import Branch
from app.modules.billing.models.financial_controls import BillingDayClose, BranchBillingSettings


def branch_zone(branch):
    try:
        return ZoneInfo(branch.timezone or "UTC")
    except (ZoneInfoNotFoundError, ValueError, TypeError) as error:
        raise HTTPException(409, "Correct the branch time zone before posting financial activity") from error


def day_bounds(branch, day):
    zone = branch_zone(branch)
    return (datetime.combine(day,time.min,zone).astimezone(timezone.utc),
            datetime.combine(day+timedelta(days=1),time.min,zone).astimezone(timezone.utc))


async def lock_financial_branch(session, organization_id, branch_id, exclusive=False):
    key = int.from_bytes(sha256(f"billing-day:{organization_id}:{branch_id}".encode()).digest()[:8],"big",signed=True)
    lock = func.pg_advisory_xact_lock if exclusive else func.pg_advisory_xact_lock_shared
    await session.execute(select(lock(key)))


async def open_posting(session, organization_id, branch_id):
    await lock_financial_branch(session, organization_id, branch_id)
    branch = await session.scalar(select(Branch).where(Branch.organization_id==organization_id,Branch.id==branch_id).with_for_update(read=True).execution_options(populate_existing=True))
    if branch is None:
        raise HTTPException(404,"Branch not found")
    now = await session.scalar(select(func.clock_timestamp()))
    day = now.astimezone(branch_zone(branch)).date()
    closed = await session.scalar(select(BillingDayClose.id).where(
        BillingDayClose.organization_id==organization_id,BillingDayClose.branch_id==branch_id,
        BillingDayClose.business_date==day,BillingDayClose.reopened_at.is_(None)))
    if closed:
        raise HTTPException(409,"This business day is closed. An authorized manager must reopen it before posting.")
    return branch, now


async def billing_settings(session, organization_id, branch_id):
    row = await session.get(BranchBillingSettings,(organization_id,branch_id))
    return {"default_tax_rate_percent":str(row.default_tax_rate_percent) if row else "0.00",
            "allow_credit_sales":row.allow_credit_sales if row else True}
