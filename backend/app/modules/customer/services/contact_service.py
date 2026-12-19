"""Shared contact identity rules. A shared number is not proof of one person."""
import re
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.modules.customer.models.contact_point import ContactPoint
from app.modules.customer.models.customer_contact_point import CustomerContactPoint


def normalize_contact(contact_type: str, value: str | None) -> str | None:
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    if contact_type == "EMAIL":
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", cleaned):
            raise ValueError("Enter a valid email address")
        return cleaned.lower()
    if contact_type != "PHONE" or not re.fullmatch(r"\+?[0-9() .\-]+", cleaned):
        raise ValueError("Use digits and standard phone punctuation")
    digits = re.sub(r"[^0-9]", "", cleaned)
    if digits.startswith("00"):
        digits = digits[2:]
    if not 7 <= len(digits) <= 15:
        raise ValueError("Phone numbers must contain 7 to 15 digits, including any country code")
    return digits


def normalized_contact_expression(kind, column):
    if kind == "EMAIL":
        return func.lower(func.trim(column))
    digits = func.regexp_replace(column, "[^0-9]", "", "g")
    return case((digits.like("00%"), func.substr(digits, 3)), else_=digits)


async def lock_contacts(session, organization_id, phone=None, email=None):
    # Fixed phone/email order across create/update/conversion prevents lock inversion.
    for kind, value in (("PHONE", phone), ("EMAIL", email)):
        normalized = normalize_contact(kind, value)
        if normalized:
            key = int.from_bytes(sha256(f"contact:{organization_id}:{kind}:{normalized}".encode()).digest()[:8],
                                 "big", signed=True)
            await session.execute(select(func.pg_advisory_xact_lock(key)))


async def sync_customer_contact(session: AsyncSession, organization_id: UUID, customer_id: UUID,
                                contact_type: str, value: str | None, *, primary: bool = False, actor_user_id: UUID | None = None) -> None:
    normalized = normalize_contact(contact_type, value)  # Validate before touching existing links.
    if normalized:
        await lock_contacts(session, organization_id, value if contact_type == "PHONE" else None,
                            value if contact_type == "EMAIL" else None)
        points = list(await session.scalars(select(ContactPoint).where(
            ContactPoint.organization_id == organization_id, ContactPoint.contact_type == contact_type,
            normalized_contact_expression(contact_type, ContactPoint.normalized_value) == normalized
        ).order_by((ContactPoint.status == "ACTIVE").desc(), ContactPoint.created_at, ContactPoint.id)))
        point = points[0] if points else None
        if point is not None and point.status != "ACTIVE":
            raise HTTPException(409, "This contact is inactive. Review it before linking it again.")
        if point is None:
            point = ContactPoint(organization_id=organization_id, contact_type=contact_type,
                                 value=(value or "").strip(), normalized_value=normalized, status="ACTIVE")
            session.add(point)
            await session.flush()
    else:
        point = None
    old = list(await session.scalars(select(CustomerContactPoint).join(
        ContactPoint, ContactPoint.id == CustomerContactPoint.contact_point_id
    ).where(CustomerContactPoint.organization_id == organization_id,
            CustomerContactPoint.customer_id == customer_id,
            ContactPoint.organization_id == organization_id, ContactPoint.contact_type == contact_type)))
    retained = next((link for link in old if point and link.contact_point_id == point.id), None)
    for link in old:
        if link is not retained:
            from app.modules.customer.models.customer_consent_event import CustomerConsentEvent as Event
            latest = list(await session.scalars(select(Event).where(
                Event.organization_id == organization_id, Event.customer_id == customer_id,
                Event.contact_point_id == link.contact_point_id
            ).distinct(Event.purpose,Event.channel).order_by(Event.purpose,Event.channel,Event.revision.desc())))
            for previous in latest:
                if previous.decision == "GRANTED":
                    if actor_user_id is None:
                        raise HTTPException(409,"An actor is required to withdraw consent when changing this contact")
                    session.add(Event(organization_id=organization_id,customer_id=customer_id,
                        contact_point_id=link.contact_point_id,purpose=previous.purpose,channel=previous.channel,
                        decision="DENIED",revision=previous.revision+1,actor_user_id=actor_user_id,
                        evidence="Contact removed or changed; a fresh decision is required before reuse."))
            await session.delete(link)
    await session.flush()
    if retained:
        retained.is_primary = primary
    elif point:
        session.add(CustomerContactPoint(organization_id=organization_id, customer_id=customer_id,
                                        contact_point_id=point.id, is_primary=primary))
