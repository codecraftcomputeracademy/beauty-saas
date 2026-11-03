from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_permission
from app.modules.customer.models.lead import Lead
from app.modules.customer.models.customer import Customer
from app.modules.customer.services.contact_service import sync_customer_contact

router = APIRouter(prefix="/leads", tags=["Leads & Enquiries"])
LEAD_STATUSES = {"NEW", "CONTACTED", "FOLLOW_UP_REQUIRED", "CONVERTED", "LOST"}

class LeadInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    lead_code: str = Field(min_length=1, max_length=50)
    full_name: str = Field(min_length=1, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    source: str | None = Field(default=None, max_length=80)
    service_interest: str | None = Field(default=None, max_length=200)
    status: str = Field(default="NEW", pattern="^(NEW|CONTACTED|FOLLOW_UP_REQUIRED|CONVERTED|LOST)$")
    follow_up_date: date | None = None
    notes: str | None = Field(default=None, max_length=4000)

class LeadStatusInput(BaseModel):
    status: str = Field(pattern="^(NEW|CONTACTED|FOLLOW_UP_REQUIRED|CONVERTED|LOST)$")

class ConvertInput(BaseModel):
    customer_code: str = Field(min_length=1, max_length=50)

def pack(x: Lead) -> dict:
    return {"id": str(x.id), "lead_code": x.lead_code, "full_name": x.full_name, "phone": x.phone, "email": x.email, "source": x.source, "service_interest": x.service_interest, "status": x.status, "follow_up_date": x.follow_up_date.isoformat() if x.follow_up_date else None, "notes": x.notes, "customer_id": str(x.customer_id) if x.customer_id else None, "created_at": x.created_at.isoformat() if x.created_at else None}

@router.get("", dependencies=[Depends(require_permission("LEAD_VIEW"))])
async def list_leads(q: str | None = Query(default=None, max_length=200), status_filter: str | None = Query(default=None, alias="status", pattern="^(NEW|CONTACTED|FOLLOW_UP_REQUIRED|CONVERTED|LOST)$"), current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    stmt = select(Lead).where(Lead.organization_id == current.organization_id)
    if status_filter: stmt = stmt.where(Lead.status == status_filter)
    if q:
        p = f"%{q.strip()}%"
        stmt = stmt.where(or_(Lead.full_name.ilike(p), Lead.lead_code.ilike(p), Lead.phone.ilike(p), Lead.email.ilike(p), Lead.service_interest.ilike(p)))
    return [pack(x) for x in (await session.execute(stmt.order_by(Lead.created_at.desc()).limit(500))).scalars().all()]

@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("LEAD_CREATE"))])
async def create_lead(request: LeadInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = Lead(organization_id=current.organization_id, lead_code=request.lead_code.strip().upper(), full_name=request.full_name.strip(), phone=request.phone or None, email=(request.email or "").strip().lower() or None, source=request.source or None, service_interest=request.service_interest or None, status=request.status, follow_up_date=request.follow_up_date, notes=request.notes or None)
    session.add(item)
    try:
        await session.commit(); await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Could not save lead; check the lead code and try again") from exc
    return pack(item)

@router.patch("/{lead_id}", dependencies=[Depends(require_permission("LEAD_UPDATE"))])
async def update_lead(lead_id: UUID, request: LeadInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = (await session.execute(select(Lead).where(Lead.id == lead_id, Lead.organization_id == current.organization_id))).scalar_one_or_none()
    if item is None: raise HTTPException(status_code=404, detail="Lead not found")
    for key, value in request.model_dump().items(): setattr(item, key, value)
    item.lead_code = item.lead_code.strip().upper(); item.email = (item.email or "").strip().lower() or None
    try:
        await session.commit(); await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Could not update lead; check the lead code") from exc
    return pack(item)

@router.patch("/{lead_id}/status", dependencies=[Depends(require_permission("LEAD_UPDATE"))])
async def update_lead_status(lead_id: UUID, request: LeadStatusInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = (await session.execute(select(Lead).where(Lead.id == lead_id, Lead.organization_id == current.organization_id))).scalar_one_or_none()
    if item is None: raise HTTPException(status_code=404, detail="Lead not found")
    item.status = request.status; await session.commit(); return {"id": str(item.id), "status": item.status}

@router.post("/{lead_id}/convert", dependencies=[Depends(require_permission("LEAD_UPDATE"))])
async def convert_lead(lead_id: UUID, request: ConvertInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = (await session.execute(select(Lead).where(Lead.id == lead_id, Lead.organization_id == current.organization_id).with_for_update())).scalar_one_or_none()
    if item is None: raise HTTPException(status_code=404, detail="Lead not found")
    if item.customer_id: return {"id": str(item.id), "customer_id": str(item.customer_id), "status": item.status}
    if item.status == "LOST": raise HTTPException(status_code=409, detail="A lost lead cannot be converted")
    customer = Customer(organization_id=current.organization_id, customer_code=request.customer_code.strip().upper(), first_name=item.full_name[:100], display_name=item.full_name, notes=item.notes, status="ACTIVE")
    session.add(customer)
    try:
        await session.flush()
        await sync_customer_contact(session, current.organization_id, customer.id, "PHONE", item.phone, primary=True)
        await sync_customer_contact(session, current.organization_id, customer.id, "EMAIL", item.email)
        item.customer_id = customer.id
        item.status = "CONVERTED"
        await session.commit()
    except IntegrityError as exc:
        await session.rollback(); raise HTTPException(status_code=409, detail="Lead conversion conflicted with an existing customer or contact record") from exc
    return {"id": str(item.id), "customer_id": str(customer.id), "status": item.status}
