from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_organization_permission
from app.modules.customer.models.customer import Customer
from app.modules.customer.models.customer_relationship import CustomerRelationship
from app.modules.customer.models.customer_relationship_type import CustomerRelationshipType

router = APIRouter(prefix="/customer-relationships", tags=["Customer Relationships"])


class RelationshipTypeInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=1000)


class RelationshipInput(BaseModel):
    customer_id: UUID
    related_customer_id: UUID
    relationship_type_id: UUID


class StatusInput(BaseModel):
    status: str = Field(pattern="^(ACTIVE|INACTIVE)$")


@router.get("/types", dependencies=[Depends(require_organization_permission("CUSTOMER_RELATIONSHIP_VIEW"))])
async def list_types(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    rows = (await session.execute(select(CustomerRelationshipType).where(CustomerRelationshipType.organization_id == current.organization_id).order_by(CustomerRelationshipType.name))).scalars().all()
    return [{"id": str(x.id), "code": x.code, "name": x.name, "description": x.description, "status": x.status} for x in rows]


@router.post("/types", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_organization_permission("CUSTOMER_RELATIONSHIP_MANAGE"))])
async def create_type(request: RelationshipTypeInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = CustomerRelationshipType(organization_id=current.organization_id, code=request.code.strip().upper(), name=request.name.strip(), description=(request.description or "").strip() or None, status=True)
    session.add(item)
    try:
        await session.commit()
        await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Relationship type code or name already exists") from exc
    return {"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "status": item.status}


@router.patch("/types/{type_id}", dependencies=[Depends(require_organization_permission("CUSTOMER_RELATIONSHIP_MANAGE"))])
async def update_type(type_id: UUID, request: RelationshipTypeInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = (await session.execute(select(CustomerRelationshipType).where(CustomerRelationshipType.id == type_id, CustomerRelationshipType.organization_id == current.organization_id))).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Relationship type not found")
    item.code, item.name, item.description = request.code.strip().upper(), request.name.strip(), (request.description or "").strip() or None
    try:
        await session.commit()
        await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Relationship type code or name already exists") from exc
    return {"id": str(item.id), "code": item.code, "name": item.name, "description": item.description, "status": item.status}


@router.get("", dependencies=[Depends(require_organization_permission("CUSTOMER_RELATIONSHIP_VIEW"))])
async def list_relationships(q: str | None = Query(default=None, max_length=200), current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    statement = select(CustomerRelationship, Customer, CustomerRelationshipType).join(Customer, (Customer.id == CustomerRelationship.customer_id) & (Customer.organization_id == CustomerRelationship.organization_id)).join(CustomerRelationshipType, (CustomerRelationshipType.id == CustomerRelationship.relationship_type_id) & (CustomerRelationshipType.organization_id == CustomerRelationship.organization_id)).where(CustomerRelationship.organization_id == current.organization_id)
    rows = (await session.execute(statement.order_by(CustomerRelationship.created_at.desc()))).all()
    output = []
    for rel, customer, rel_type in rows:
        related = (await session.execute(select(Customer).where(Customer.id == rel.related_customer_id, Customer.organization_id == current.organization_id))).scalar_one_or_none()
        if related is None:
            continue
        source_name = customer.display_name or f"{customer.first_name} {customer.last_name or ''}".strip()
        related_name = related.display_name or f"{related.first_name} {related.last_name or ''}".strip()
        if q and q.casefold() not in f"{source_name} {related_name} {rel_type.name}".casefold():
            continue
        output.append({"id": str(rel.id), "customer_id": str(customer.id), "customer_name": source_name, "related_customer_id": str(related.id), "related_customer_name": related_name, "relationship_type_id": str(rel_type.id), "relationship_type_name": rel_type.name, "status": rel.status})
    return output


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_organization_permission("CUSTOMER_RELATIONSHIP_MANAGE"))])
async def create_relationship(request: RelationshipInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    if request.customer_id == request.related_customer_id:
        raise HTTPException(status_code=422, detail="A customer cannot be related to themselves")
    customer_ids = {request.customer_id, request.related_customer_id}
    valid_customers = (await session.execute(select(Customer.id).where(Customer.organization_id == current.organization_id, Customer.id.in_(customer_ids)))).scalars().all()
    if len(set(valid_customers)) != 2:
        raise HTTPException(status_code=404, detail="One or both customers were not found in this organization")
    rel_type = (await session.execute(select(CustomerRelationshipType).where(CustomerRelationshipType.id == request.relationship_type_id, CustomerRelationshipType.organization_id == current.organization_id, CustomerRelationshipType.status.is_(True)))).scalar_one_or_none()
    if rel_type is None:
        raise HTTPException(status_code=404, detail="Active relationship type not found")
    item = CustomerRelationship(organization_id=current.organization_id, customer_id=request.customer_id, related_customer_id=request.related_customer_id, relationship_type_id=request.relationship_type_id, status="ACTIVE")
    session.add(item)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="This customer relationship already exists") from exc
    return {"id": str(item.id), "status": item.status}


@router.patch("/{relationship_id}/status", dependencies=[Depends(require_organization_permission("CUSTOMER_RELATIONSHIP_MANAGE"))])
async def set_relationship_status(relationship_id: UUID, request: StatusInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = (await session.execute(select(CustomerRelationship).where(CustomerRelationship.id == relationship_id, CustomerRelationship.organization_id == current.organization_id))).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Customer relationship not found")
    item.status = request.status
    await session.commit()
    return {"id": str(item.id), "status": item.status}
