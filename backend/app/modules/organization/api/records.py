from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_permission
from app.infrastructure.storage import create_storage_backend
from app.modules.organization.models.organization import Organization
from app.modules.organization.models.organization_records import OrganizationRegistration, OrganizationContact, OrganizationAddress, OrganizationBankAccount

router = APIRouter(prefix="/organization", tags=["Organization"])
AUTH = [Depends(require_permission("ORGANIZATION_MANAGE"))]

class RegistrationIn(BaseModel):
    registration_type: str = Field(min_length=2, max_length=40)
    registration_number: str = Field(min_length=1, max_length=100)
    issuing_authority: str | None = None
    issued_on: date | None = None
    expires_on: date | None = None
    status: str = "ACTIVE"
    notes: str | None = None
class ContactIn(BaseModel):
    contact_type: str = "GENERAL"
    name: str = Field(min_length=1, max_length=200)
    designation: str | None = None
    email: str | None = None
    phone: str | None = None
    is_primary: bool = False
    notes: str | None = None
class AddressIn(BaseModel):
    address_type: str = "REGISTERED"
    label: str | None = None
    address_line_1: str = Field(min_length=1, max_length=250)
    address_line_2: str | None = None
    landmark: str | None = None
    city: str = Field(min_length=1, max_length=100)
    state: str = Field(min_length=1, max_length=100)
    postal_code: str = Field(min_length=1, max_length=20)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    is_primary: bool = False
class BankIn(BaseModel):
    bank_name: str = Field(min_length=1, max_length=150)
    account_holder_name: str = Field(min_length=1, max_length=200)
    account_number: str = Field(min_length=4, max_length=100)
    ifsc_code: str = Field(min_length=11, max_length=20)
    branch_name: str | None = None
    account_type: str = "CURRENT"
    is_primary: bool = False

async def _list(session, model, org_id):
    rows = (await session.execute(select(model).where(model.organization_id == org_id).order_by(model.created_at.desc()))).scalars().all()
    return [_out(x) for x in rows]
def _out(x):
    d = {c.name: getattr(x, c.name) for c in x.__table__.columns}
    for k,v in list(d.items()):
        if hasattr(v, "isoformat"): d[k] = v.isoformat()
    if isinstance(x, OrganizationBankAccount):
        d["account_number_masked"] = "•" * max(0, len(x.account_number)-4) + x.account_number[-4:]
        d.pop("account_number", None)
    d["id"] = str(x.id); d["organization_id"] = str(x.organization_id)
    return d
async def _create(session, model, payload, org_id):
    data = payload.model_dump()
    if data.get("is_primary"):
        await session.execute(model.__table__.update().where(model.organization_id == org_id).values(is_primary=False))
    row = model(organization_id=org_id, **data); session.add(row); await session.commit(); await session.refresh(row); return _out(row)
async def _delete(session, model, record_id, org_id):
    row = (await session.execute(select(model).where(model.id == record_id, model.organization_id == org_id))).scalar_one_or_none()
    if row is None: raise HTTPException(404, "Record not found")
    await session.delete(row); await session.commit(); return {"deleted": True}

async def _update(session, model, record_id, payload, org_id):
    row = (await session.execute(select(model).where(model.id == record_id, model.organization_id == org_id))).scalar_one_or_none()
    if row is None:
        raise HTTPException(404, "Record not found")
    data = payload.model_dump()
    if data.get("is_primary"):
        await session.execute(model.__table__.update().where(model.organization_id == org_id, model.id != record_id).values(is_primary=False))
    for key, value in data.items():
        setattr(row, key, value)
    await session.commit()
    await session.refresh(row)
    return _out(row)

@router.get("/registrations", dependencies=AUTH)
async def registrations(c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _list(s, OrganizationRegistration, c.organization_id)
@router.post("/registrations", dependencies=AUTH)
async def add_registration(p: RegistrationIn, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _create(s, OrganizationRegistration, p, c.organization_id)
@router.put("/registrations/{record_id}", dependencies=AUTH)
async def update_registration(record_id: UUID, p: RegistrationIn, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)):
    return await _update(s, OrganizationRegistration, record_id, p, c.organization_id)
@router.delete("/registrations/{record_id}", dependencies=AUTH)
async def del_registration(record_id: UUID, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _delete(s, OrganizationRegistration, record_id, c.organization_id)
@router.get("/contacts", dependencies=AUTH)
async def contacts(c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _list(s, OrganizationContact, c.organization_id)
@router.post("/contacts", dependencies=AUTH)
async def add_contact(p: ContactIn, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _create(s, OrganizationContact, p, c.organization_id)
@router.put("/contacts/{record_id}", dependencies=AUTH)
async def update_contact(record_id: UUID, p: ContactIn, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)):
    return await _update(s, OrganizationContact, record_id, p, c.organization_id)
@router.delete("/contacts/{record_id}", dependencies=AUTH)
async def del_contact(record_id: UUID, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _delete(s, OrganizationContact, record_id, c.organization_id)
@router.get("/addresses", dependencies=AUTH)
async def addresses(c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _list(s, OrganizationAddress, c.organization_id)
@router.post("/addresses", dependencies=AUTH)
async def add_address(p: AddressIn, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _create(s, OrganizationAddress, p, c.organization_id)
@router.put("/addresses/{record_id}", dependencies=AUTH)
async def update_address(record_id: UUID, p: AddressIn, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)):
    return await _update(s, OrganizationAddress, record_id, p, c.organization_id)
@router.delete("/addresses/{record_id}", dependencies=AUTH)
async def del_address(record_id: UUID, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _delete(s, OrganizationAddress, record_id, c.organization_id)
@router.get("/banking", dependencies=AUTH)
async def banking(c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _list(s, OrganizationBankAccount, c.organization_id)
@router.post("/banking", dependencies=AUTH)
async def add_bank(p: BankIn, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _create(s, OrganizationBankAccount, p, c.organization_id)
@router.put("/banking/{record_id}", dependencies=AUTH)
async def update_bank(record_id: UUID, p: BankIn, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)):
    return await _update(s, OrganizationBankAccount, record_id, p, c.organization_id)
@router.delete("/banking/{record_id}", dependencies=AUTH)
async def del_bank(record_id: UUID, c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)): return await _delete(s, OrganizationBankAccount, record_id, c.organization_id)

@router.post("/branding/logo", dependencies=AUTH)
async def upload_logo(file: UploadFile=File(...), c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)):
    content = await file.read(5 * 1024 * 1024 + 1)
    storage = create_storage_backend()
    try: key = await storage.save_image(c.organization_id, "organization-branding", content)
    except ValueError as exc: raise HTTPException(422, str(exc)) from exc
    org = (await s.execute(select(Organization).where(Organization.id == c.organization_id))).scalar_one()
    old = org.logo_file_key; org.logo_file_key = key; await s.commit()
    if old:
        try: await storage.delete(c.organization_id, old)
        except (ValueError, OSError): pass
    return {"logo_file_key": key}
@router.get("/branding/logo", dependencies=AUTH)
async def get_logo(c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)):
    from fastapi.responses import Response
    org = (await s.execute(select(Organization).where(Organization.id == c.organization_id))).scalar_one()
    if not org.logo_file_key: raise HTTPException(404, "Organisation logo not found")
    try: content, mime = await create_storage_backend().read_image(c.organization_id, org.logo_file_key)
    except (ValueError, FileNotFoundError): raise HTTPException(404, "Organisation logo not found")
    return Response(content, media_type=mime, headers={"Cache-Control": "private, max-age=300"})
@router.delete("/branding/logo", dependencies=AUTH)
async def delete_logo(c: CurrentUserContext=Depends(get_current_user_context), s: AsyncSession=Depends(get_db_session)):
    org = (await s.execute(select(Organization).where(Organization.id == c.organization_id))).scalar_one()
    old = org.logo_file_key; org.logo_file_key = None; await s.commit()
    if old:
        try: await create_storage_backend().delete(c.organization_id, old)
        except (ValueError, OSError): pass
    return {"deleted": True}
