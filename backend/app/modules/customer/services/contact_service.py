from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.customer.models.contact_point import ContactPoint
from app.modules.customer.models.customer_contact_point import CustomerContactPoint


async def sync_customer_contact(
    session: AsyncSession,
    organization_id: UUID,
    customer_id: UUID,
    contact_type: str,
    value: str | None,
    *,
    primary: bool = False,
) -> None:
    """Replace a customer's contact of one type, preserving shared contacts."""
    old_links = await session.execute(
        select(CustomerContactPoint)
        .join(ContactPoint, ContactPoint.id == CustomerContactPoint.contact_point_id)
        .where(
            CustomerContactPoint.organization_id == organization_id,
            CustomerContactPoint.customer_id == customer_id,
            ContactPoint.contact_type == contact_type,
        )
    )
    for link in old_links.scalars().all():
        await session.delete(link)
    await session.flush()

    cleaned = (value or "").strip()
    if not cleaned:
        return
    normalized = cleaned.lower() if contact_type == "EMAIL" else "".join(cleaned.split())
    existing_result = await session.execute(
        select(ContactPoint).where(
            ContactPoint.organization_id == organization_id,
            ContactPoint.contact_type == contact_type,
            ContactPoint.normalized_value == normalized,
        )
    )
    point = existing_result.scalar_one_or_none()
    if point is None:
        point = ContactPoint(
            organization_id=organization_id,
            contact_type=contact_type,
            value=cleaned,
            normalized_value=normalized,
            status="ACTIVE",
        )
        session.add(point)
        await session.flush()
    session.add(
        CustomerContactPoint(
            organization_id=organization_id,
            customer_id=customer_id,
            contact_point_id=point.id,
            is_primary=primary,
        )
    )
