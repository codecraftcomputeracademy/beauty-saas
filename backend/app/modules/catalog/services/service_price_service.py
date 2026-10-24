
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_price import ServicePrice
from app.modules.organization.models.branch import Branch


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


async def _get_service(
    session: AsyncSession,
    organization_id: UUID,
    service_id: UUID,
) -> Service:
    result = await session.execute(
        select(Service).where(
            Service.id == service_id,
            Service.organization_id == organization_id,
        )
    )
    service = result.scalar_one_or_none()

    if service is None:
        raise ValueError("Service not found")

    if service.status != "ACTIVE":
        raise ValueError("Cannot manage pricing for an inactive service")

    return service


async def _validate_branch(
    session: AsyncSession,
    organization_id: UUID,
    branch_id: UUID | None,
) -> None:
    if branch_id is None:
        return

    result = await session.execute(
        select(Branch).where(
            Branch.id == branch_id,
            Branch.organization_id == organization_id,
        )
    )
    branch = result.scalar_one_or_none()

    if branch is None:
        raise ValueError("Branch not found in this organization")

    if branch.status != "ACTIVE":
        raise ValueError("Cannot assign pricing to an inactive branch")


async def create_service_price(
    session: AsyncSession,
    organization_id: UUID,
    service_id: UUID,
    price: Decimal,
    branch_id: UUID | None = None,
    effective_from: datetime | None = None,
) -> ServicePrice:
    """Create a price for an organization-wide service or a specific branch."""

    await _get_service(session, organization_id, service_id)
    await _validate_branch(session, organization_id, branch_id)

    price = Decimal(str(price))

    if not price.is_finite() or price < Decimal("0"):
        raise ValueError("Price must be a finite, non-negative amount")

    if price.as_tuple().exponent < -2:
        raise ValueError("Price cannot have more than two decimal places")

    start = effective_from or _utc_now()

    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("effective_from must include a timezone")

    # End any currently effective price in the same scope at the new start.
    # Future scheduled prices are not modified.
    existing_result = await session.execute(
        select(ServicePrice)
        .where(
            ServicePrice.organization_id == organization_id,
            ServicePrice.service_id == service_id,
            ServicePrice.branch_id == branch_id,
            ServicePrice.effective_from <= start,
            (
                (ServicePrice.effective_until.is_(None))
                | (ServicePrice.effective_until > start)
            ),
        )
        .with_for_update()
    )
    existing_prices = existing_result.scalars().all()

    for existing in existing_prices:
        if existing.effective_from >= start:
            raise ValueError(
                "A price already exists with this effective start time"
            )

        existing.effective_until = start

    new_price = ServicePrice(
        organization_id=organization_id,
        service_id=service_id,
        branch_id=branch_id,
        price=price,
        effective_from=start,
    )

    session.add(new_price)
    await session.flush()
    return new_price


async def get_service_price(
    session: AsyncSession,
    organization_id: UUID,
    service_id: UUID,
    branch_id: UUID | None = None,
    at_time: datetime | None = None,
) -> ServicePrice | None:
    """Get branch pricing first, falling back to organization-wide pricing."""

    await _get_service(session, organization_id, service_id)

    moment = at_time or _utc_now()

    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("at_time must include a timezone")

    async def find_price(scope_branch_id: UUID | None) -> ServicePrice | None:
        result = await session.execute(
            select(ServicePrice)
            .where(
                ServicePrice.organization_id == organization_id,
                ServicePrice.service_id == service_id,
                ServicePrice.branch_id == scope_branch_id,
                ServicePrice.effective_from <= moment,
                (
                    (ServicePrice.effective_until.is_(None))
                    | (ServicePrice.effective_until > moment)
                ),
            )
            .order_by(ServicePrice.effective_from.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    if branch_id is not None:
        await _validate_branch(session, organization_id, branch_id)
        branch_price = await find_price(branch_id)

        if branch_price is not None:
            return branch_price

    return await find_price(None)


async def list_service_price_history(
    session: AsyncSession,
    organization_id: UUID,
    service_id: UUID,
    branch_id: UUID | None = None,
) -> list[ServicePrice]:
    """List prices for one scope, newest effective start first."""

    result = await session.execute(
        select(ServicePrice)
        .join(
            Service,
            (Service.id == ServicePrice.service_id)
            & (Service.organization_id == ServicePrice.organization_id),
        )
        .where(
            ServicePrice.organization_id == organization_id,
            ServicePrice.service_id == service_id,
            ServicePrice.branch_id == branch_id,
        )
        .order_by(ServicePrice.effective_from.desc())
    )

    return list(result.scalars().all())


async def end_service_price(
    session: AsyncSession,
    organization_id: UUID,
    price_id: UUID,
    effective_until: datetime | None = None,
) -> ServicePrice:
    """End a price's effective period without deleting its history."""

    result = await session.execute(
        select(ServicePrice)
        .where(
            ServicePrice.id == price_id,
            ServicePrice.organization_id == organization_id,
        )
        .with_for_update()
    )
    price_record = result.scalar_one_or_none()

    if price_record is None:
        raise ValueError("Service price not found")

    end_time = effective_until or _utc_now()

    if end_time.tzinfo is None or end_time.utcoffset() is None:
        raise ValueError("effective_until must include a timezone")

    if end_time <= price_record.effective_from:
        raise ValueError("effective_until must be after effective_from")

    if (
        price_record.effective_until is not None
        and end_time > price_record.effective_until
    ):
        raise ValueError("Cannot extend an already-ended price period")

    price_record.effective_until = end_time
    await session.flush()
    return price_record
