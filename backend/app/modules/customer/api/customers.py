from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_organization_permission
from app.modules.customer.models.customer import Customer
from app.modules.customer.models.contact_point import ContactPoint
from app.modules.customer.models.customer_contact_point import CustomerContactPoint
from app.modules.customer.services.contact_service import sync_customer_contact

router = APIRouter(prefix="/customers", tags=["Customers"])


class CustomerInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    customer_code: str = Field(min_length=1, max_length=50)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    display_name: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    date_of_birth: date | None = None
    gender: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=4000)


class CustomerStatusInput(BaseModel):
    status: str


def _customer_dict(customer: Customer, contacts: dict[str, str]) -> dict:
    return {
        "id": str(customer.id),
        "customer_code": customer.customer_code,
        "first_name": customer.first_name,
        "last_name": customer.last_name,
        "display_name": customer.display_name,
        "phone": contacts.get("PHONE"),
        "email": contacts.get("EMAIL"),
        "date_of_birth": customer.date_of_birth.isoformat() if customer.date_of_birth else None,
        "gender": customer.gender,
        "notes": customer.notes,
        "status": customer.status,
        "created_at": customer.created_at.isoformat() if customer.created_at else None,
        "updated_at": customer.updated_at.isoformat() if customer.updated_at else None,
    }


async def _contact_values(session: AsyncSession, organization_id: UUID, customer_ids: list[UUID]) -> dict[UUID, dict[str, str]]:
    if not customer_ids:
        return {}
    result = await session.execute(
        select(CustomerContactPoint.customer_id, ContactPoint.contact_type, ContactPoint.value)
        .join(ContactPoint, ContactPoint.id == CustomerContactPoint.contact_point_id)
        .where(
            CustomerContactPoint.organization_id == organization_id,
            CustomerContactPoint.customer_id.in_(customer_ids),
            ContactPoint.organization_id == organization_id,
            ContactPoint.status == "ACTIVE",
        )
        .order_by(CustomerContactPoint.is_primary.desc(), CustomerContactPoint.created_at.asc())
    )
    values: dict[UUID, dict[str, str]] = {}
    for customer_id, contact_type, value in result.all():
        values.setdefault(customer_id, {}).setdefault(contact_type.upper(), value)
    return values


async def _response(session: AsyncSession, organization_id: UUID, customer: Customer) -> dict:
    contacts = await _contact_values(session, organization_id, [customer.id])
    return _customer_dict(customer, contacts.get(customer.id, {}))


@router.get("", dependencies=[Depends(require_organization_permission("CUSTOMER_VIEW"))])
async def list_customers(
    q: str | None = Query(default=None, max_length=200),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(ACTIVE|INACTIVE)$"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    statement = select(Customer).where(Customer.organization_id == current.organization_id)
    if status_filter:
        statement = statement.where(Customer.status == status_filter)
    if q:
        pattern = f"%{q.strip()}%"
        matching_phone_customer_ids = (
            select(CustomerContactPoint.customer_id)
            .join(ContactPoint, ContactPoint.id == CustomerContactPoint.contact_point_id)
            .where(
                CustomerContactPoint.organization_id == current.organization_id,
                ContactPoint.organization_id == current.organization_id,
                ContactPoint.contact_type == "PHONE",
                ContactPoint.status == "ACTIVE",
                ContactPoint.value.ilike(pattern),
            )
        )
        statement = statement.where(
            (Customer.customer_code.ilike(pattern))
            | (Customer.first_name.ilike(pattern))
            | (Customer.last_name.ilike(pattern))
            | (Customer.display_name.ilike(pattern))
            | Customer.id.in_(matching_phone_customer_ids)
        )
    statement = statement.order_by(Customer.created_at.desc()).offset(offset).limit(limit)
    customers = list((await session.execute(statement)).scalars().all())
    contact_map = await _contact_values(session, current.organization_id, [item.id for item in customers])
    return [_customer_dict(item, contact_map.get(item.id, {})) for item in customers]


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_organization_permission("CUSTOMER_CREATE"))])
async def create_customer(
    request: CustomerInput,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    customer = Customer(
        organization_id=current.organization_id,
        customer_code=request.customer_code.strip().upper(),
        first_name=request.first_name.strip(),
        last_name=(request.last_name or "").strip() or None,
        display_name=(request.display_name or "").strip() or None,
        date_of_birth=request.date_of_birth,
        gender=request.gender,
        notes=request.notes,
        status="ACTIVE",
    )
    session.add(customer)
    try:
        await session.flush()
        await sync_customer_contact(session, current.organization_id, customer.id, "PHONE", request.phone, primary=True)
        await sync_customer_contact(session, current.organization_id, customer.id, "EMAIL", request.email if request.email else None)
        await session.commit()
        await session.refresh(customer)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Customer code already exists in this organization") from exc
    return await _response(session, current.organization_id, customer)


@router.patch("/{customer_id}", dependencies=[Depends(require_organization_permission("CUSTOMER_UPDATE"))])
async def update_customer(
    customer_id: UUID,
    request: CustomerInput,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Customer).where(Customer.id == customer_id, Customer.organization_id == current.organization_id))
    customer = result.scalar_one_or_none()
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer.customer_code = request.customer_code.strip().upper()
    customer.first_name = request.first_name.strip()
    customer.last_name = (request.last_name or "").strip() or None
    customer.display_name = (request.display_name or "").strip() or None
    customer.date_of_birth = request.date_of_birth
    customer.gender = request.gender
    customer.notes = request.notes
    try:
        await sync_customer_contact(session, current.organization_id, customer.id, "PHONE", request.phone, primary=True)
        await sync_customer_contact(session, current.organization_id, customer.id, "EMAIL", request.email if request.email else None)
        await session.commit()
        await session.refresh(customer)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Customer code or contact information conflicts with an existing record") from exc
    return await _response(session, current.organization_id, customer)


@router.patch("/{customer_id}/status", dependencies=[Depends(require_organization_permission("CUSTOMER_UPDATE"))])
async def set_customer_status(
    customer_id: UUID,
    request: CustomerStatusInput,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    if request.status not in {"ACTIVE", "INACTIVE"}:
        raise HTTPException(status_code=422, detail="Status must be ACTIVE or INACTIVE")
    result = await session.execute(select(Customer).where(Customer.id == customer_id, Customer.organization_id == current.organization_id))
    customer = result.scalar_one_or_none()
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    customer.status = request.status
    await session.commit()
    await session.refresh(customer)
    return await _response(session, current.organization_id, customer)
