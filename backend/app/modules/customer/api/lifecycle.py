from datetime import datetime
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func, or_, and_, String
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_organization_permission, require_permission
from app.modules.authorization.branch_permissions import accessible_branch_ids
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.customer.api.customers import _response
from app.modules.customer.models.customer import Customer
from app.modules.customer.models.portal_account import CustomerPortalAccount
from app.modules.customer.models.customer_contact_point import CustomerContactPoint
from app.modules.customer.models.contact_point import ContactPoint
from app.modules.customer.models.customer_consent_event import CustomerConsentEvent
from app.modules.customer.models.customer_relationship import CustomerRelationship
from app.modules.customer.models.lead import Lead
from app.modules.customer.services.lifecycle import customer_record, check_version, audit_customer_change
from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
from app.modules.scheduling.models.appointment import Appointment
from app.modules.scheduling.models.walk_in_queue_entry import WalkInQueueEntry
from app.modules.organization.models.branch import Branch
from app.modules.billing.models.invoice import Invoice, CustomerDepositTransaction

router=APIRouter(prefix="/customers",tags=["Customer Lifecycle"])
view=[Depends(require_organization_permission("CUSTOMER_VIEW"))]


@router.get("/{customer_id}/workspace",dependencies=view)
async def workspace(customer_id: UUID,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    customer=await customer_record(session,current.organization_id,customer_id)
    appointments=await accessible_branch_ids(session,current,"APPOINTMENT_VIEW")
    billing=await accessible_branch_ids(session,current,"BILLING_VIEW")
    can_leads=await AuthorizationService(session).has_permission(current.organization_id,current.user_id,"LEAD_VIEW")
    return {"customer":await _response(session,current.organization_id,customer),
            "history_kinds":["CHANGES"]+(["VISITS"] if appointments else [])+(["INVOICES"] if billing else [])+(["LEADS"] if can_leads else [])}


@router.get("/{customer_id}/history",dependencies=view)
async def history(customer_id: UUID,kind: str=Query("CHANGES",pattern="^(CHANGES|VISITS|INVOICES|LEADS)$"),
    offset: int=Query(0,ge=0),limit: int=Query(25,ge=1,le=100),
    current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    await customer_record(session,current.organization_id,customer_id)
    ids=select(Customer.id).where(Customer.organization_id==current.organization_id,
        or_(Customer.id==customer_id,Customer.merged_into_customer_id==customer_id))
    if kind in {"VISITS","INVOICES"}:
        allowed=await accessible_branch_ids(session,current,"APPOINTMENT_VIEW" if kind=="VISITS" else "BILLING_VIEW")
        if not allowed: raise HTTPException(403,"This history requires branch permission")
        if kind=="VISITS":
            statement=select(Appointment.id,Appointment.appointment_number.label("reference"),Appointment.branch_id,
                Branch.name.label("branch_name"),Appointment.status,Appointment.scheduled_start.label("occurred_at"),
                Appointment.customer_id).join(Branch,and_(Branch.id==Appointment.branch_id,Branch.organization_id==Appointment.organization_id)).where(
                Appointment.organization_id==current.organization_id,Appointment.customer_id.in_(ids),Appointment.branch_id.in_(allowed))
            order=Appointment.scheduled_start.desc(),Appointment.id
        else:
            statement=select(Invoice.id,Invoice.invoice_number.label("reference"),Invoice.branch_id,Branch.name.label("branch_name"),
                Invoice.status,Invoice.created_at.label("occurred_at"),Invoice.currency_code,Invoice.total_amount,
                (Invoice.total_amount-Invoice.paid_amount-Invoice.credited_amount-Invoice.transferred_amount).label("balance_due"),
                Invoice.customer_name_snapshot).join(Branch,and_(Branch.id==Invoice.branch_id,Branch.organization_id==Invoice.organization_id)).where(
                Invoice.organization_id==current.organization_id,Invoice.customer_id.in_(ids),Invoice.branch_id.in_(allowed))
            order=Invoice.created_at.desc(),Invoice.id
    elif kind=="LEADS":
        if not await AuthorizationService(session).has_permission(current.organization_id,current.user_id,"LEAD_VIEW"):
            raise HTTPException(403,"Lead history requires organization lead access")
        statement=select(Lead.id,Lead.lead_code.label("reference"),Lead.status,Lead.source,Lead.service_interest,
            Lead.created_at.label("occurred_at")).where(Lead.organization_id==current.organization_id,Lead.customer_id.in_(ids))
        order=Lead.created_at.desc(),Lead.id
    else:
        statement=select(ConfigurationAuditEvent.id,ConfigurationAuditEvent.action.label("reference"),
            ConfigurationAuditEvent.created_at.label("occurred_at"),ConfigurationAuditEvent.actor_user_id,
            ConfigurationAuditEvent.reason,ConfigurationAuditEvent.details).where(
            ConfigurationAuditEvent.organization_id==current.organization_id,
            ConfigurationAuditEvent.subject_key.in_(select(func.cast(Customer.id, String)).where(Customer.id.in_(ids))),
            ConfigurationAuditEvent.details["domain"].astext=="customer")
        order=ConfigurationAuditEvent.created_at.desc(),ConfigurationAuditEvent.id
    total=await session.scalar(select(func.count()).select_from(statement.subquery()))
    items=[dict(row) for row in (await session.execute(statement.order_by(*order).offset(offset).limit(limit))).mappings()]
    return {"items":items,"total":total,"kind":kind,"offset":offset,"limit":limit}


def consent_pack(row):
    return {"id":str(row.id),"contact_point_id":str(row.contact_point_id),"purpose":row.purpose,"channel":row.channel,
            "decision":row.decision,"revision":row.revision,"evidence":row.evidence,"recorded_at":row.recorded_at.isoformat()}


@router.get("/{customer_id}/consents",dependencies=view)
async def consents(customer_id: UUID,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    await customer_record(session,current.organization_id,customer_id)
    points=list(await session.scalars(select(ContactPoint).join(CustomerContactPoint,and_(
        CustomerContactPoint.contact_point_id==ContactPoint.id,CustomerContactPoint.organization_id==ContactPoint.organization_id
    )).where(CustomerContactPoint.organization_id==current.organization_id,CustomerContactPoint.customer_id==customer_id,ContactPoint.status=="ACTIVE")))
    E=CustomerConsentEvent
    query=select(E).where(E.organization_id==current.organization_id,E.customer_id==customer_id)
    latest=list(await session.scalars(query.distinct(E.contact_point_id,E.purpose,E.channel)
        .order_by(E.contact_point_id,E.purpose,E.channel,E.revision.desc())))
    events=list(await session.scalars(query.order_by(E.recorded_at.desc(),E.id).limit(50)))
    return {"contacts":[{"id":str(x.id),"type":x.contact_type,"value":x.value} for x in points],
            "decisions":[consent_pack(x) for x in latest if x.contact_point_id in {p.id for p in points}],
            "recent_history":[consent_pack(x) for x in events],"default_decision":"NOT_RECORDED"}


class ConsentInput(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True)
    contact_point_id: UUID
    purpose: str=Field(pattern="^(APPOINTMENT|MARKETING)$")
    channel: str=Field(pattern="^(SMS|WHATSAPP|EMAIL|CALL)$")
    decision: str=Field(pattern="^(GRANTED|DENIED)$")
    evidence: str=Field(min_length=5,max_length=500)
    expected_event_id: UUID | None = None


@router.post("/{customer_id}/consents",dependencies=[*view,Depends(require_organization_permission("CUSTOMER_UPDATE"))])
async def record_consent(customer_id: UUID,request: ConsentInput,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    customer=await customer_record(session,current.organization_id,customer_id,lock=True,editable=True)
    point=await session.scalar(select(ContactPoint).join(CustomerContactPoint,and_(
        CustomerContactPoint.contact_point_id==ContactPoint.id,CustomerContactPoint.organization_id==ContactPoint.organization_id
    )).where(CustomerContactPoint.organization_id==current.organization_id,CustomerContactPoint.customer_id==customer_id,
        ContactPoint.id==request.contact_point_id,ContactPoint.status=="ACTIVE"))
    if point is None or point.contact_type!=("EMAIL" if request.channel=="EMAIL" else "PHONE"):
        raise HTTPException(422,"Select a current contact that supports this channel")
    E=CustomerConsentEvent
    latest=await session.scalar(select(E).where(E.organization_id==current.organization_id,E.customer_id==customer_id,
        E.contact_point_id==point.id,E.purpose==request.purpose,E.channel==request.channel).order_by(E.revision.desc()).limit(1))
    if latest and latest.decision==request.decision and latest.evidence==request.evidence and latest.actor_user_id==current.user_id:
        return consent_pack(latest)
    if (latest.id if latest else None)!=request.expected_event_id:
        raise HTTPException(409,"Consent changed. Reload and review the latest decision.")
    if customer.status!="ACTIVE" and request.decision=="GRANTED":
        raise HTTPException(409,"Activate the customer before recording a new grant")
    row=E(organization_id=current.organization_id,customer_id=customer_id,contact_point_id=point.id,
        purpose=request.purpose,channel=request.channel,decision=request.decision,evidence=request.evidence,
        actor_user_id=current.user_id,revision=latest.revision+1 if latest else 1)
    session.add(row)
    audit_customer_change(session,current,"CUSTOMER_CONSENT_RECORDED",customer_id,
        details={"purpose":row.purpose,"channel":row.channel,"decision":row.decision,"revision":row.revision})
    await session.commit()
    await session.refresh(row)
    return consent_pack(row)


class MergeInput(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True)
    target_customer_id: UUID
    expected_source_updated_at: datetime
    expected_target_updated_at: datetime
    reason: str=Field(min_length=5,max_length=500)


@router.post("/{customer_id}/merge",dependencies=[*view,Depends(require_permission("CUSTOMER_MERGE"))])
async def merge_customer(customer_id: UUID,request: MergeInput,current: CurrentUserContext=Depends(get_current_user_context),session: AsyncSession=Depends(get_db_session)):
    if customer_id==request.target_customer_id: raise HTTPException(422,"Choose two different customers")
    customers=list(await session.scalars(select(Customer).where(Customer.organization_id==current.organization_id,
        Customer.id.in_([customer_id,request.target_customer_id])).order_by(Customer.id).with_for_update().execution_options(populate_existing=True)))
    if len(customers)!=2: raise HTTPException(404,"Customer not found")
    source=next(x for x in customers if x.id==customer_id)
    target=next(x for x in customers if x.id==request.target_customer_id)
    if source.merged_into_customer_id==target.id:
        return {"source_id":str(source.id),"customer_id":str(target.id),"status":"MERGED"}
    if source.merged_into_customer_id or target.merged_into_customer_id or target.status!="ACTIVE":
        raise HTTPException(409,"Choose an unmerged source and an active retained customer")
    check_version(source.updated_at,request.expected_source_updated_at)
    check_version(target.updated_at,request.expected_target_updated_at)
    history_checks=[(CustomerPortalAccount,CustomerPortalAccount.customer_id==source.id),
        (Appointment,Appointment.customer_id==source.id),(WalkInQueueEntry,WalkInQueueEntry.customer_id==source.id),
        (Invoice,Invoice.customer_id==source.id),(CustomerDepositTransaction,CustomerDepositTransaction.customer_id==source.id),
        (CustomerRelationship,or_(CustomerRelationship.customer_id==source.id,CustomerRelationship.related_customer_id==source.id)),
        (Customer,Customer.merged_into_customer_id==source.id)]
    for model,condition in history_checks:
        if await session.scalar(select(model.id).where(model.organization_id==current.organization_id,condition).limit(1)):
            raise HTTPException(409,"This source has customer access, booking, financial, relationship or prior merge history. Keep it separate; no history or balance was moved.")
    # Preserve the target profile and primary contact. Copy only an absent contact type.
    points=(await session.execute(select(CustomerContactPoint,ContactPoint).join(ContactPoint,and_(
        ContactPoint.id==CustomerContactPoint.contact_point_id,ContactPoint.organization_id==CustomerContactPoint.organization_id
    )).where(CustomerContactPoint.organization_id==current.organization_id,CustomerContactPoint.customer_id.in_([source.id,target.id]),
        ContactPoint.status=="ACTIVE"))).all()
    target_types={p.contact_type for link,p in points if link.customer_id==target.id}
    for link,point in points:
        if link.customer_id==source.id and point.contact_type not in target_types:
            session.add(CustomerContactPoint(organization_id=current.organization_id,customer_id=target.id,
                contact_point_id=point.id,is_primary=point.contact_type=="PHONE" and not any(l.is_primary for l,p in points if l.customer_id==target.id)))
            target_types.add(point.contact_type)
    source.merged_into_customer_id=target.id
    source.status="INACTIVE"
    source.updated_at=func.clock_timestamp()
    target.updated_at=func.clock_timestamp()
    audit_customer_change(session,current,"CUSTOMER_MERGED",source.id,reason=request.reason,
        details={"target_customer_id":str(target.id),"consent_inherited":False,"history_moved":False})
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409,"The customers changed during merge. Reload and review them.") from exc
    return {"source_id":str(source.id),"customer_id":str(target.id),"status":"MERGED"}
