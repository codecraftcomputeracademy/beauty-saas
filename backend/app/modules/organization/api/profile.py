from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_permission
from app.modules.organization.models.organization import Organization

router = APIRouter(prefix="/organization", tags=["Organization"])


class OrganizationProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    legal_name: str | None = Field(default=None, max_length=250)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=30)
    website: str | None = Field(default=None, max_length=500)
    timezone: str | None = Field(default=None, min_length=1, max_length=50)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    locale: str | None = Field(default=None, min_length=2, max_length=20)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    description: str | None = None


def _out(item: Organization) -> dict:
    return {
        "id": str(item.id), "client_id": item.client_id, "name": item.name,
        "legal_name": item.legal_name, "slug": item.slug, "code": item.code,
        "hostname": item.hostname, "email": item.email, "phone": item.phone,
        "website": item.website, "logo_file_key": item.logo_file_key,
        "timezone": item.timezone, "currency_code": item.currency_code,
        "locale": item.locale, "country_code": item.country_code,
        "status": item.status, "validity_until": item.validity_until.isoformat(),
        "description": item.description,
    }


@router.get("/profile", dependencies=[Depends(require_permission("ORGANIZATION_MANAGE"))])
async def get_organization_profile(
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Organization).where(Organization.id == current.organization_id))
    organization = result.scalar_one_or_none()
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    return _out(organization)


@router.patch("/profile", dependencies=[Depends(require_permission("ORGANIZATION_MANAGE"))])
async def update_organization_profile(
    request: OrganizationProfileUpdate,
    current: CurrentUserContext = Depends(get_current_user_context),
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(select(Organization).where(Organization.id == current.organization_id))
    organization = result.scalar_one_or_none()
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    values = request.model_dump(exclude_unset=True)
    for key, value in values.items():
        if key in {"name", "timezone", "currency_code", "locale", "country_code"} and value is None:
            raise HTTPException(status_code=422, detail=f"{key} cannot be null")
        if isinstance(value, str):
            value = value.strip()
            if key in {"name", "timezone", "currency_code", "locale", "country_code"} and not value:
                raise HTTPException(status_code=422, detail=f"{key} cannot be blank")
            if key in {"currency_code", "country_code"}:
                value = value.upper()
        setattr(organization, key, value or None if key in {"legal_name", "email", "phone", "website", "description"} else value)
    await session.commit()
    await session.refresh(organization)
    return _out(organization)
