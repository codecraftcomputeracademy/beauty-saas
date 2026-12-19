from datetime import datetime
from fastapi import HTTPException
from sqlalchemy import select
from app.core.request_context import request_correlation
from app.modules.customer.models.customer import Customer
from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent


def check_version(actual: datetime, expected: datetime | None):
    if expected is None or actual != expected:
        raise HTTPException(409, "This record changed or has not been refreshed. Reload it before saving.")


async def customer_record(session, organization_id, customer_id, *, lock=False, editable=False):
    query = select(Customer).where(Customer.id == customer_id, Customer.organization_id == organization_id)
    if lock:
        query = query.with_for_update()
    customer = await session.scalar(query.execution_options(populate_existing=True))
    if customer is None:
        raise HTTPException(404, "Customer not found")
    if editable and customer.merged_into_customer_id is not None:
        raise HTTPException(409, "This customer was merged. Open the retained customer record.")
    return customer


def audit_customer_change(session, current, action, subject_id, *, details=None, reason=None, domain="customer"):
    session.add(ConfigurationAuditEvent(organization_id=current.organization_id, actor_user_id=current.user_id,
        action=action, scope_type="ORGANIZATION", subject_key=str(subject_id), reason=reason,
        details={"domain":domain, "request_id":request_correlation.get(), **(details or {})}))
