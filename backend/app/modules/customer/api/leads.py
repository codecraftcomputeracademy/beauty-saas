from datetime import date, datetime
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import ValidationError, BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select, or_, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_permission
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.customer.models.lead import Lead
from app.modules.customer.models.customer import Customer
from app.modules.customer.services.contact_service import normalize_contact, normalized_contact_expression
from app.modules.customer.services.customer_search import literal_pattern
from app.modules.customer.services.lifecycle import check_version, customer_record, audit_customer_change
from app.modules.customer.api.customers import CustomerInput, _create_entity

router = APIRouter(prefix="/leads", tags=["Leads & Enquiries"])
OPEN_STATUSES = {"NEW","CONTACTED","FOLLOW_UP_REQUIRED","LOST"}


class LeadInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    lead_code: str = Field(min_length=1,max_length=50)
    full_name: str = Field(min_length=1,max_length=200)
    phone: str | None = Field(None,max_length=40)
    email: str | None = Field(None,max_length=255)
    source: str | None = Field(None,max_length=80)
    service_interest: str | None = Field(None,max_length=200)
    status: str = Field("NEW",pattern="^(NEW|CONTACTED|FOLLOW_UP_REQUIRED|LOST)$")
    follow_up_date: date | None = None
    notes: str | None = Field(None,max_length=4000)
    expected_updated_at: datetime | None = None

    @field_validator("phone","email")
    @classmethod
    def contact(cls,value,info):
        normalize_contact("PHONE" if info.field_name=="phone" else "EMAIL",value)
        return value

    @model_validator(mode="after")
    def follow_up_required(self):
        if self.status=="FOLLOW_UP_REQUIRED" and self.follow_up_date is None:
            raise ValueError("A follow-up date is required")
        return self


class LeadStatusInput(BaseModel):
    status: str = Field(pattern="^(NEW|CONTACTED|FOLLOW_UP_REQUIRED|LOST)$")
    follow_up_date: date | None = None
    expected_updated_at: datetime | None = None


class ConvertInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    customer_code: str | None = Field(None,min_length=1,max_length=50)
    existing_customer_id: UUID | None = None
    expected_updated_at: datetime | None = None
    allow_shared_contact: bool = False

    @model_validator(mode="after")
    def one_target(self):
        if bool(self.customer_code)==bool(self.existing_customer_id):
            raise ValueError("Choose a new customer code or one existing customer")
        return self


def pack(x):
    return {key:(str(getattr(x,key)) if key in {"id","customer_id"} and getattr(x,key) else
            getattr(x,key).isoformat() if key in {"follow_up_date","created_at","updated_at"} and getattr(x,key)
            else getattr(x,key)) for key in ("id","lead_code","full_name","phone","email","source","service_interest",
                                            "status","follow_up_date","notes","customer_id","created_at","updated_at")} | {
                "conversion_review_required":x.status=="CONVERTED" and x.customer_id is None}


async def locked_lead(session,current,lead_id):
    item=await session.scalar(select(Lead).where(Lead.id==lead_id,Lead.organization_id==current.organization_id)
                              .with_for_update().execution_options(populate_existing=True))
    if item is None: raise HTTPException(404,"Lead not found")
    return item


@router.get("",dependencies=[Depends(require_permission("LEAD_VIEW"))])
async def list_leads(q: str|None=Query(None,max_length=200),
    status_filter: str|None=Query(None,alias="status",pattern="^(NEW|CONTACTED|FOLLOW_UP_REQUIRED|CONVERTED|LOST)$"),
    offset: int=Query(0,ge=0),limit: int=Query(50,ge=1,le=500),include_total: bool=False,
    current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    stmt=select(Lead).where(Lead.organization_id==current.organization_id)
    if status_filter: stmt=stmt.where(Lead.status==status_filter)
    if q and q.strip():
        pattern=literal_pattern(q.strip())
        conditions=[column.ilike(pattern,escape="\\") for column in
                    (Lead.full_name,Lead.lead_code,Lead.phone,Lead.email,Lead.source,Lead.service_interest)]
        try: phone=normalize_contact("PHONE",q)
        except ValueError: phone=None
        if phone: conditions.append(normalized_contact_expression("PHONE",Lead.phone).like("%"+phone+"%"))
        stmt=stmt.where(or_(*conditions))
    total=await session.scalar(select(func.count()).select_from(stmt.subquery())) if include_total else None
    rows=list(await session.scalars(stmt.order_by(Lead.created_at.desc(),Lead.id).offset(offset).limit(limit)))
    return {"items":[pack(x) for x in rows],"total":total} if include_total else [pack(x) for x in rows]


@router.post("",status_code=status.HTTP_201_CREATED,dependencies=[Depends(require_permission("LEAD_CREATE"))])
async def create_lead(request: LeadInput,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    fields=request.model_dump(exclude={"expected_updated_at"})
    fields.update(lead_code=request.lead_code.upper(),email=(request.email or "").lower() or None)
    item=Lead(organization_id=current.organization_id,**fields)
    session.add(item)
    try:
        await session.flush()
        audit_customer_change(session,current,"LEAD_CREATED",item.id,domain="lead")
        await session.commit()
        await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409,"Lead code already exists") from exc
    return pack(item)


@router.patch("/{lead_id}",dependencies=[Depends(require_permission("LEAD_UPDATE"))])
async def update_lead(lead_id: UUID,request: LeadInput,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    item=await locked_lead(session,current,lead_id)
    if item.customer_id or item.status=="CONVERTED":
        raise HTTPException(409,"Converted enquiries are retained as history. Open the customer, or resolve an unlinked conversion.")
    check_version(item.updated_at,request.expected_updated_at)
    for key,value in request.model_dump(exclude={"expected_updated_at"}).items(): setattr(item,key,value)
    item.lead_code=item.lead_code.upper()
    item.email=(item.email or "").lower() or None
    item.updated_at=func.clock_timestamp()
    try:
        audit_customer_change(session,current,"LEAD_UPDATED",item.id,domain="lead",details={"status":item.status})
        await session.commit()
        await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409,"Lead code already exists") from exc
    return pack(item)


@router.patch("/{lead_id}/status",dependencies=[Depends(require_permission("LEAD_UPDATE"))])
async def update_lead_status(lead_id: UUID,request: LeadStatusInput,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    item=await locked_lead(session,current,lead_id)
    if item.customer_id or item.status=="CONVERTED": raise HTTPException(409,"Use the customer record after conversion")
    check_version(item.updated_at,request.expected_updated_at)
    follow_up=request.follow_up_date or item.follow_up_date
    if request.status=="FOLLOW_UP_REQUIRED" and follow_up is None: raise HTTPException(422,"A follow-up date is required")
    before=item.status
    item.status=request.status
    item.follow_up_date=follow_up
    item.updated_at=func.clock_timestamp()
    audit_customer_change(session,current,"LEAD_STATUS_CHANGED",item.id,domain="lead",details={"before":before,"after":item.status})
    await session.commit()
    await session.refresh(item)
    return pack(item)


@router.post("/{lead_id}/convert",dependencies=[Depends(require_permission("LEAD_UPDATE"))])
async def convert_lead(lead_id: UUID,request: ConvertInput,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    auth=AuthorizationService(session)
    action="CUSTOMER_VIEW" if request.existing_customer_id else "CUSTOMER_CREATE"
    if not await auth.has_organization_permission(current.organization_id,current.user_id,action):
        raise HTTPException(403,"Customer access is required for this conversion mode")
    item=await locked_lead(session,current,lead_id)
    if item.customer_id:
        linked=await customer_record(session,current.organization_id,item.customer_id)
        same = request.existing_customer_id==linked.id if request.existing_customer_id else request.customer_code.upper()==linked.customer_code
        if not same: raise HTTPException(409,"This lead was already converted to a different customer")
        return {"id":str(item.id),"customer_id":str(linked.id),"status":item.status}
    if item.status=="LOST": raise HTTPException(409,"Reopen and review a lost lead before converting it")
    check_version(item.updated_at,request.expected_updated_at)
    try:
        if request.existing_customer_id:
            customer=await customer_record(session,current.organization_id,request.existing_customer_id,lock=True,editable=True)
            if customer.status!="ACTIVE": raise HTTPException(409,"Select an active customer")
        else:
            parts=item.full_name.split(" ",1)
            customer=await _create_entity(session,current,CustomerInput(customer_code=request.customer_code,
                first_name=parts[0][:100],last_name=parts[1][:100] if len(parts)>1 else None,display_name=item.full_name,
                phone=item.phone,email=item.email,notes=item.notes,allow_shared_contact=request.allow_shared_contact))
        item.customer_id=customer.id
        item.status="CONVERTED"
        item.updated_at=func.clock_timestamp()
        audit_customer_change(session,current,"LEAD_CONVERTED",item.id,domain="lead",
            details={"customer_id":str(customer.id),"linked_existing":bool(request.existing_customer_id)})
        await session.commit()
    except ValidationError as exc:
        await session.rollback()
        raise HTTPException(422,"Review the lead contact details before creating a customer, or explicitly link an existing customer.") from exc
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409,"Conversion conflicts with an existing code or contact. Refresh and review the customer.") from exc
    return {"id":str(item.id),"customer_id":str(customer.id),"status":item.status}
