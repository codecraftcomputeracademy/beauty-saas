"""Versioned plan administration; purchase integration is a separate workflow."""
import logging
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.core.request_context import request_correlation
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.authorization.branch_permissions import accessible_branch_ids
from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
from app.modules.organization.models.branch import Branch
from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.membership.models.plan import BenefitPlan, BenefitPlanVersion
from app.modules.membership.schemas.plans import PlanCreateIn, PlanPublishIn, PlanStatusIn
from app.modules.membership.services.plan_definitions import normalized_definition

router=APIRouter(prefix="/memberships/plans",tags=["Membership and Package Plans"])
MANAGE="MEMBERSHIP_PLAN_MANAGE"
logger=logging.getLogger(__name__)

async def authorize_plan(session,current,*,write=False,branch_id=None):
    auth=AuthorizationService(session)
    if await auth.has_permission(current.organization_id,current.user_id,MANAGE):
        return
    if write or branch_id is None:
        if not write and await auth.has_permission(current.organization_id,current.user_id,"MEMBERSHIP_VIEW"):
            return
        logger.warning("membership_plan_denied scope=organization action=%s request_id=%s",MANAGE if write else "MEMBERSHIP_VIEW",request_correlation.get())
        raise HTTPException(403,"Organization plan administration is required")
    for code in ("MEMBERSHIP_VIEW", "MEMBERSHIP_SELL"):
        if await auth.has_permission(current.organization_id,current.user_id,code,branch_id=branch_id):
            return
    logger.warning("membership_plan_denied scope=%s action=MEMBERSHIP_VIEW request_id=%s",branch_id,request_correlation.get())
    raise HTTPException(403,"Plan access is required for this branch")

def plan_out(plan,version):
    return {"id":str(plan.id),"code":plan.code,"kind":plan.kind,"status":plan.status,
            "revision":plan.revision,"version_id":str(version.id),"version_revision":version.revision,
            "definition":version.definition,"created_at":version.created_at.isoformat()}


def audit(session,current,plan,action,reason,version=None):
    session.add(ConfigurationAuditEvent(organization_id=current.organization_id,actor_user_id=current.user_id,
        action=action,scope_type="ORGANIZATION",subject_key=str(plan.id),reason=reason,
        details={"domain":"memberships","request_id":request_correlation.get(),"revision":plan.revision,
                 "version_id":str(version.id) if version else None,"status":plan.status}))

async def current_version(session,plan):
    return await session.scalar(select(BenefitPlanVersion).where(
        BenefitPlanVersion.organization_id==plan.organization_id,BenefitPlanVersion.plan_id==plan.id
    ).order_by(BenefitPlanVersion.revision.desc()).limit(1))

@router.get("/context")
async def plan_context(current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    auth=AuthorizationService(session)
    can_manage=await auth.has_permission(current.organization_id,current.user_id,MANAGE)
    organization_access=can_manage or await auth.has_permission(current.organization_id,current.user_id,"MEMBERSHIP_VIEW")
    ids=set(await accessible_branch_ids(session,current,"MEMBERSHIP_VIEW"))
    if can_manage:
        ids.update(await session.scalars(select(Branch.id).where(Branch.organization_id==current.organization_id,Branch.status=="ACTIVE")))
    if not organization_access and not ids:raise HTTPException(403,"Plan access is required")
    branches=(await session.scalars(select(Branch).where(Branch.organization_id==current.organization_id,Branch.id.in_(ids),
        Branch.status=="ACTIVE").order_by(Branch.name,Branch.id))).all()
    return {"organization_access":organization_access,"can_manage":can_manage,
        "branches":[{"id":str(b.id),"name":b.name,"currency_code":b.currency_code} for b in branches]}

@router.get("/lookups")
async def plan_lookups(search:str=Query("",max_length=100),offset:int=Query(0,ge=0),
        current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    await authorize_plan(session,current,write=True)
    branches=(await session.scalars(select(Branch).where(Branch.organization_id==current.organization_id,Branch.status=="ACTIVE").order_by(Branch.name))).all()
    statement=select(Service).join(ServiceCategory,and_(ServiceCategory.id==Service.category_id,ServiceCategory.organization_id==Service.organization_id)).where(
        Service.organization_id==current.organization_id,Service.status=="ACTIVE",ServiceCategory.status=="ACTIVE")
    if search.strip():
        escaped=search.strip().replace("\\","\\\\").replace("%","\\%").replace("_","\\_")
        statement=statement.where(or_(Service.name.ilike("%"+escaped+"%",escape="\\"),Service.code.ilike("%"+escaped+"%",escape="\\")))
    services=(await session.scalars(statement.order_by(Service.name,Service.id).offset(offset).limit(26))).all()
    return {"branches":[{"id":str(item.id),"name":item.name,"currency_code":item.currency_code} for item in branches],
            "services":[{"id":str(item.id),"name":item.name,"code":item.code} for item in services[:25]],
            "has_more":len(services)>25}

@router.get("")
async def list_plans(branch_id:UUID|None=None,kind:str|None=Query(None,pattern="^(MEMBERSHIP|PACKAGE)$"),
        search:str=Query("",max_length=100),include_archived:bool=False,offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),
        current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    await authorize_plan(session,current,branch_id=branch_id)
    latest=select(BenefitPlanVersion.id).where(BenefitPlanVersion.plan_id==BenefitPlan.id,
        BenefitPlanVersion.organization_id==BenefitPlan.organization_id).order_by(BenefitPlanVersion.revision.desc()).limit(1).correlate(BenefitPlan).scalar_subquery()
    statement=select(BenefitPlan,BenefitPlanVersion).join(BenefitPlanVersion,BenefitPlanVersion.id==latest).where(BenefitPlan.organization_id==current.organization_id)
    if not include_archived:statement=statement.where(BenefitPlan.status=="ACTIVE")
    if kind:statement=statement.where(BenefitPlan.kind==kind)
    if branch_id:
        branch=await session.scalar(select(Branch).where(Branch.organization_id==current.organization_id,Branch.id==branch_id,Branch.status=="ACTIVE"))
        if branch is None:raise HTTPException(404,"Active branch not found")
        statement=statement.where(BenefitPlanVersion.definition["eligible_branch_ids"].contains([str(branch_id)]),
                                  BenefitPlanVersion.definition["currency_code"].astext==branch.currency_code)
    if search.strip():
        escaped=search.strip().replace("\\","\\\\").replace("%","\\%").replace("_","\\_")
        statement=statement.where(or_(BenefitPlan.code.ilike("%"+escaped+"%",escape="\\"),
            BenefitPlanVersion.definition["name"].astext.ilike("%"+escaped+"%",escape="\\")))
    total=await session.scalar(select(func.count()).select_from(statement.subquery()))
    rows=(await session.execute(statement.order_by(BenefitPlan.code,BenefitPlan.id).offset(offset).limit(limit))).all()
    can_manage=await AuthorizationService(session).has_permission(current.organization_id,current.user_id,MANAGE)
    return {"items":[plan_out(plan,version) for plan,version in rows],"total":total,"can_manage":can_manage}

@router.post("",status_code=201)
async def create_plan(request:PlanCreateIn,current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    await authorize_plan(session,current,write=True)
    definition=await normalized_definition(session,current,request.definition)
    plan=BenefitPlan(organization_id=current.organization_id,code=request.code,kind=request.definition.kind,
                     status="ACTIVE",revision=1,created_by_user_id=current.user_id)
    session.add(plan)
    try:
        await session.flush()
    except IntegrityError as error:
        await session.rollback()
        raise HTTPException(409,"This plan code already exists. Open the existing plan.") from error
    version=BenefitPlanVersion(organization_id=current.organization_id,plan_id=plan.id,revision=1,
                              definition=definition,reason=request.reason,created_by_user_id=current.user_id)
    session.add(version);await session.flush()
    audit(session,current,plan,"MEMBERSHIP_PLAN_CREATED",request.reason,version)
    result=plan_out(plan,version);await session.commit();return result

@router.put("/{plan_id}")
async def publish_plan(plan_id:UUID,request:PlanPublishIn,current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    await authorize_plan(session,current,write=True)
    plan=await session.scalar(select(BenefitPlan).where(BenefitPlan.organization_id==current.organization_id,BenefitPlan.id==plan_id).with_for_update())
    if plan is None:raise HTTPException(404,"Plan not found")
    await authorize_plan(session,current,write=True)
    if plan.revision!=request.expected_revision:raise HTTPException(409,"Plan changed. Reload and review current terms.")
    if request.definition.kind!=plan.kind:raise HTTPException(422,"A plan's benefit type cannot be changed")
    definition=await normalized_definition(session,current,request.definition)
    plan.revision+=1
    version=BenefitPlanVersion(organization_id=current.organization_id,plan_id=plan.id,revision=plan.revision,
                              definition=definition,reason=request.reason,created_by_user_id=current.user_id)
    session.add(version);await session.flush()
    audit(session,current,plan,"MEMBERSHIP_PLAN_PUBLISHED",request.reason,version)
    result=plan_out(plan,version);await session.commit();return result

@router.put("/{plan_id}/status")
async def plan_status(plan_id:UUID,request:PlanStatusIn,current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    await authorize_plan(session,current,write=True)
    plan=await session.scalar(select(BenefitPlan).where(BenefitPlan.organization_id==current.organization_id,BenefitPlan.id==plan_id).with_for_update())
    if plan is None:raise HTTPException(404,"Plan not found")
    await authorize_plan(session,current,write=True)
    if plan.revision!=request.expected_revision:raise HTTPException(409,"Plan changed. Reload and review current terms.")
    if plan.status!=request.status:
        plan.status=request.status;plan.revision+=1
        audit(session,current,plan,"MEMBERSHIP_PLAN_STATUS_CHANGED",request.reason)
    version=await current_version(session,plan)
    result=plan_out(plan,version);await session.commit();return result

@router.get("/{plan_id}/versions")
async def plan_versions(plan_id:UUID,offset:int=Query(0,ge=0),current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    await authorize_plan(session,current)
    plan=await session.scalar(select(BenefitPlan).where(BenefitPlan.organization_id==current.organization_id,BenefitPlan.id==plan_id))
    if plan is None:raise HTTPException(404,"Plan not found")
    rows=(await session.scalars(select(BenefitPlanVersion).where(BenefitPlanVersion.organization_id==current.organization_id,
        BenefitPlanVersion.plan_id==plan_id).order_by(BenefitPlanVersion.revision.desc()).offset(offset).limit(26))).all()
    return {"items":[{**plan_out(plan,version),"reason":version.reason} for version in rows[:25]],"has_more":len(rows)>25}
