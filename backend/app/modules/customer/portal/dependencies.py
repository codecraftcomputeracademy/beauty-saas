"""Customer authentication never returns a staff CurrentUserContext."""
from datetime import date
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select, func

from app.core.config import settings
from app.core.dependencies import bearer_scheme, get_db_session
from app.modules.organization.services.organization_service import OrganizationService
from app.modules.customer.models.customer import Customer
from app.modules.customer.models.portal_account import CustomerPortalAccount, CustomerPortalSession
from .security import decode_portal_token


def portal_enabled():
    if not settings.customer_portal_enabled:
        raise HTTPException(503, "Customer access has not been enabled by the salon")


async def portal_organization(request: Request, session=Depends(get_db_session)):
    portal_enabled()
    org = await OrganizationService(session).get_by_hostname(request.url.hostname or "")
    if org is None or org.status != "ACTIVE" or org.validity_until < date.today():
        raise HTTPException(401, "Customer authentication failed")
    return org


def authentication_error():
    return HTTPException(401, "Customer authentication failed", headers={"WWW-Authenticate": "Bearer"})


async def current_customer(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    org=Depends(portal_organization), session=Depends(get_db_session),
):
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise authentication_error()
    try:
        current = decode_portal_token(credentials.credentials)
    except jwt.PyJWTError:
        raise authentication_error()
    if current.organization_id != org.id:
        raise authentication_error()
    valid = await session.scalar(select(CustomerPortalSession.id).join(CustomerPortalAccount,
        (CustomerPortalAccount.id == CustomerPortalSession.account_id) &
        (CustomerPortalAccount.organization_id == CustomerPortalSession.organization_id)
    ).join(Customer, (Customer.id == CustomerPortalAccount.customer_id) &
        (Customer.organization_id == CustomerPortalAccount.organization_id)).where(
        CustomerPortalSession.id == current.session_id,
        CustomerPortalSession.organization_id == current.organization_id,
        CustomerPortalSession.account_id == current.account_id,
        CustomerPortalSession.generation == CustomerPortalAccount.generation,
        CustomerPortalSession.expires_at > func.now(),
        CustomerPortalAccount.customer_id == current.customer_id,
        CustomerPortalAccount.status == "ACTIVE", Customer.status == "ACTIVE",
        Customer.merged_into_customer_id.is_(None),
    ))
    if valid is None:
        raise authentication_error()
    return current
