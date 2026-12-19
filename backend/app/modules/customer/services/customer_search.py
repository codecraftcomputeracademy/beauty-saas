import re
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import aliased
from app.modules.customer.models.customer import Customer
from app.modules.customer.models.contact_point import ContactPoint
from app.modules.customer.models.customer_contact_point import CustomerContactPoint
from app.modules.customer.services.contact_service import normalize_contact, normalized_contact_expression


def literal_pattern(value):
    return "%" + value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def customer_search_clause(organization_id, query):
    term = " ".join(query.strip().split())
    pattern = literal_pattern(term)
    matched = aliased(Customer)
    name_matches = or_(matched.customer_code.ilike(pattern, escape="\\"),
        matched.first_name.ilike(pattern, escape="\\"), matched.last_name.ilike(pattern, escape="\\"),
        matched.display_name.ilike(pattern, escape="\\"),
        func.concat(matched.first_name, " ", func.coalesce(matched.last_name, "")).ilike(pattern, escape="\\"))
    contact_matches = or_(ContactPoint.value.ilike(pattern, escape="\\"),
                          ContactPoint.normalized_value.ilike(pattern, escape="\\"))
    if re.fullmatch(r"\+?[0-9() .\-]+", term):
        digits = re.sub("[^0-9]", "", term)
        if digits.startswith("00"): digits = digits[2:]
        if len(digits) >= 3:
            contact_matches = or_(contact_matches, and_(ContactPoint.contact_type == "PHONE",
                normalized_contact_expression("PHONE", ContactPoint.normalized_value).like("%"+digits+"%")))
    contacts = select(CustomerContactPoint.customer_id).join(ContactPoint, and_(
        ContactPoint.id == CustomerContactPoint.contact_point_id,
        ContactPoint.organization_id == CustomerContactPoint.organization_id
    )).where(CustomerContactPoint.organization_id == organization_id, ContactPoint.status == "ACTIVE", contact_matches)
    matches = select(func.coalesce(matched.merged_into_customer_id, matched.id)).where(
        matched.organization_id == organization_id, or_(name_matches, matched.id.in_(contacts)))
    return Customer.id.in_(matches)


async def contact_matches(session, organization_id, phone=None, email=None, exclude_id=None):
    conditions = []
    for kind, value in (("PHONE",phone),("EMAIL",email)):
        normalized = normalize_contact(kind, value)
        if normalized:
            conditions.append(and_(ContactPoint.contact_type == kind,
                normalized_contact_expression(kind, ContactPoint.normalized_value) == normalized))
    if not conditions:
        return []
    matched = aliased(Customer)
    matches = select(func.coalesce(matched.merged_into_customer_id, matched.id)).join(CustomerContactPoint, and_(
        CustomerContactPoint.customer_id == matched.id,
        CustomerContactPoint.organization_id == matched.organization_id
    )).join(ContactPoint, and_(ContactPoint.id == CustomerContactPoint.contact_point_id,
        ContactPoint.organization_id == CustomerContactPoint.organization_id)).where(
        matched.organization_id == organization_id, ContactPoint.status == "ACTIVE", or_(*conditions))
    statement = select(Customer).where(Customer.organization_id == organization_id, Customer.id.in_(matches))
    if exclude_id:
        statement = statement.where(Customer.id != exclude_id)
    return list(await session.scalars(statement.order_by(Customer.customer_code).limit(20)))
