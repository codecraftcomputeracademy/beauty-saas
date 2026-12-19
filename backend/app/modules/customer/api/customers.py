from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_organization_permission
from app.modules.customer.models.customer import Customer
from app.modules.customer.models.contact_point import ContactPoint
from app.modules.customer.models.customer_contact_point import CustomerContactPoint
from app.modules.customer.services.contact_service import sync_customer_contact, normalize_contact, lock_contacts
from app.modules.customer.services.customer_search import customer_search_clause, contact_matches
from app.modules.customer.services.lifecycle import customer_record, check_version, audit_customer_change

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
    expected_updated_at: datetime | None = None
    allow_shared_contact: bool = False

    @field_validator("phone", "email")
    @classmethod
    def validate_contact(cls, value, info):
        normalize_contact("PHONE" if info.field_name == "phone" else "EMAIL", value)
        return value



class CustomerStatusInput(BaseModel):
    status: str
    expected_updated_at: datetime | None = None


def _customer_dict(customer: Customer, contacts: dict[str, str]) -> dict:
    return {
        "id": str(customer.id),
        "customer_code": customer.customer_code,
        "merged_into_customer_id": str(customer.merged_into_customer_id) if customer.merged_into_customer_id else None,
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
async def list_customers(q: str | None = Query(None, max_length=200),
    status_filter: str | None = Query(None, alias="status", pattern="^(ACTIVE|INACTIVE)$"),
    offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=500),
    sort: str = Query("created_at", pattern="^(name|code|status|created_at)$"), include_total: bool = False,
    current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    statement = select(Customer).where(Customer.organization_id == current.organization_id)
    if status_filter: statement = statement.where(Customer.status == status_filter)
    if q and q.strip(): statement = statement.where(customer_search_clause(current.organization_id, q))
    total = await session.scalar(select(func.count()).select_from(statement.subquery())) if include_total else None
    order = {"name":func.lower(func.coalesce(func.nullif(Customer.display_name, ""), Customer.first_name)),
             "code":Customer.customer_code, "status":Customer.status, "created_at":Customer.created_at.desc()}[sort]
    customers = list(await session.scalars(statement.order_by(order, Customer.id).offset(offset).limit(limit)))
    contacts = await _contact_values(session, current.organization_id, [item.id for item in customers])
    items = [_customer_dict(item, contacts.get(item.id, {})) for item in customers]
    return {"items":items,"total":total,"offset":offset,"limit":limit} if include_total else items


@router.get("/matches", dependencies=[Depends(require_organization_permission("CUSTOMER_VIEW"))])
async def matching_contacts(phone: str | None = Query(None,max_length=40), email: str | None = Query(None,max_length=255),
    exclude_id: UUID | None = None, current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session)):
    try:
        matches = await contact_matches(session,current.organization_id,phone,email,exclude_id)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    return [{"id":str(c.id),"customer_code":c.customer_code,"display_name":c.display_name or f"{c.first_name} {c.last_name or ''}".strip(),"status":c.status} for c in matches]


@router.get("/{customer_id}", dependencies=[Depends(require_organization_permission("CUSTOMER_VIEW"))])
async def get_customer(customer_id: UUID,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    return await _response(session,current.organization_id,await customer_record(session,current.organization_id,customer_id))


async def _create_entity(session,current,request):
    await lock_contacts(session,current.organization_id,request.phone,request.email)
    if not request.allow_shared_contact and await contact_matches(session,current.organization_id,request.phone,request.email):
        raise HTTPException(409,"A customer already uses this contact. Select the existing customer or explicitly confirm a different person sharing it.")
    fields=request.model_dump(exclude={"phone","email","expected_updated_at","allow_shared_contact"})
    fields["customer_code"]=request.customer_code.upper()
    customer=Customer(organization_id=current.organization_id,status="ACTIVE",**fields)
    session.add(customer)
    await session.flush()
    await sync_customer_contact(session,current.organization_id,customer.id,"PHONE",request.phone,primary=True,actor_user_id=current.user_id)
    await sync_customer_contact(session,current.organization_id,customer.id,"EMAIL",request.email,actor_user_id=current.user_id)
    audit_customer_change(session,current,"CUSTOMER_CREATED",customer.id,details={"shared_contact_confirmed":request.allow_shared_contact})
    return customer


@router.post("",status_code=status.HTTP_201_CREATED,dependencies=[Depends(require_organization_permission("CUSTOMER_CREATE"))])
async def create_customer(request: CustomerInput,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    try:
        customer=await _create_entity(session,current,request)
        await session.commit()
        await session.refresh(customer)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409,"Customer code or contact conflicts with an existing record. Refresh before retrying.") from exc
    return await _response(session,current.organization_id,customer)


@router.patch("/{customer_id}",dependencies=[Depends(require_organization_permission("CUSTOMER_UPDATE"))])
async def update_customer(customer_id: UUID,request: CustomerInput,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    customer=await customer_record(session,current.organization_id,customer_id,lock=True,editable=True)
    check_version(customer.updated_at,request.expected_updated_at)
    contacts=(await _contact_values(session,current.organization_id,[customer_id])).get(customer_id,{})
    await lock_contacts(session,current.organization_id,request.phone,request.email)
    changed_contacts={}
    contact_fields_changed=[]
    for kind,field in (("PHONE","phone"),("EMAIL","email")):
        value=getattr(request,field)
        try: old=normalize_contact(kind,contacts.get(kind))
        except ValueError: old=None
        is_changed=normalize_contact(kind,value)!=old
        changed_contacts[field]=value if is_changed else None
        if is_changed: contact_fields_changed.append(field)
    if not request.allow_shared_contact and await contact_matches(session,current.organization_id,**changed_contacts,exclude_id=customer_id):
        raise HTTPException(409,"Another customer uses the new contact. Review it and confirm sharing if this is a different person.")
    fields=request.model_dump(exclude={"phone","email","expected_updated_at","allow_shared_contact"})
    fields["customer_code"]=request.customer_code.upper()
    changed=[key for key,value in fields.items() if getattr(customer,key)!=value]
    for key,value in fields.items(): setattr(customer,key,value)
    try:
        await sync_customer_contact(session,current.organization_id,customer_id,"PHONE",request.phone,primary=True,actor_user_id=current.user_id)
        await sync_customer_contact(session,current.organization_id,customer_id,"EMAIL",request.email,actor_user_id=current.user_id)
        customer.updated_at=func.clock_timestamp()
        audit_customer_change(session,current,"CUSTOMER_UPDATED",customer_id,details={
            "fields":changed+contact_fields_changed,
            "shared_contact_confirmed":request.allow_shared_contact})
        await session.commit()
        await session.refresh(customer)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409,"Customer code or contact conflicts with an existing record.") from exc
    return await _response(session,current.organization_id,customer)


@router.patch("/{customer_id}/status",dependencies=[Depends(require_organization_permission("CUSTOMER_UPDATE"))])
async def set_customer_status(customer_id: UUID,request: CustomerStatusInput,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    if request.status not in {"ACTIVE","INACTIVE"}: raise HTTPException(422,"Status must be ACTIVE or INACTIVE")
    customer=await customer_record(session,current.organization_id,customer_id,lock=True,editable=True)
    check_version(customer.updated_at,request.expected_updated_at)
    before=customer.status
    customer.status=request.status
    if request.status == "INACTIVE":
        from app.modules.customer.portal.service import disable_for_customer
        await disable_for_customer(session, current.organization_id, customer_id, current.user_id)
    customer.updated_at=func.clock_timestamp()
    audit_customer_change(session,current,"CUSTOMER_STATUS_CHANGED",customer_id,details={"before":before,"after":request.status})
    await session.commit()
    await session.refresh(customer)
    return await _response(session,current.organization_id,customer)
