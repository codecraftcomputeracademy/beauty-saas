"""Customer contract reads and reasoned lifecycle commands."""
from datetime import date
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import and_, func, literal, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.configuration.services.workflow_availability import workflow_enabled
from app.modules.billing.models import Invoice
from app.modules.billing.services.financial_commands import begin_command, finish_command
from app.modules.billing.services.business_day import open_posting
from app.modules.customer.models.customer import Customer
from app.modules.organization.models.branch import Branch
from app.modules.membership.models.account import BenefitAccount, BenefitEvent
from app.modules.membership.schemas.purchases import PurchaseQuoteIn
from app.modules.membership.services.purchases import quote_purchase, event
from app.modules.membership.services.contract_state import account_state
from app.modules.membership.services.benefit_calculations import scheduled_pause

router = APIRouter(prefix="/memberships/accounts", tags=["Customer benefits"])

class ContractCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    idempotency_key: UUID
    expected_revision: StrictInt = Field(ge=1)
    reason: str = Field(min_length=3, max_length=250)

class PauseIn(ContractCommand):
    days: StrictInt = Field(ge=1, le=365)

class BranchExceptionIn(ContractCommand):
    eligible_branch_ids: list[UUID] = Field(min_length=1, max_length=100)

async def authorize_read(session, current, branch_id):
    auth = AuthorizationService(session)
    allowed = False
    for code in ("MEMBERSHIP_VIEW", "MEMBERSHIP_REDEEM", "MEMBERSHIP_SELL", "MEMBERSHIP_MANAGE", "MEMBERSHIP_CANCEL"):
        allowed = allowed or await auth.has_permission(current.organization_id, current.user_id, code, branch_id=branch_id)
    if not allowed:
        raise HTTPException(403, "Customer benefit access is required for this branch")
    branch = await session.scalar(select(Branch).where(
        Branch.organization_id == current.organization_id, Branch.id == branch_id, Branch.status == "ACTIVE"))
    if branch is None:
        raise HTTPException(404, "Active branch not found")
    return branch

def eligibility_clause(branch):
    latest_override = select(BenefitEvent.details["eligible_branch_ids"]).where(
        BenefitEvent.account_id == BenefitAccount.id,
        BenefitEvent.organization_id == BenefitAccount.organization_id,
        BenefitEvent.event_type == "BRANCHES_OVERRIDDEN",
    ).order_by(BenefitEvent.details["account_revision"].as_integer().desc()).limit(1).correlate(BenefitAccount).scalar_subquery()
    effective = func.coalesce(latest_override, BenefitAccount.terms["definition"]["eligible_branch_ids"])
    return and_(BenefitAccount.currency_code == branch.currency_code,
        or_(BenefitAccount.selling_branch_id == branch.id, effective.op("@>")(literal([str(branch.id)], type_=JSONB))))

async def account_document(session, current, account, branch_id, stamp, state=None):
    invoice = await session.scalar(select(Invoice).where(Invoice.organization_id == account.organization_id,
        Invoice.id == account.purchase_invoice_id))
    state = state or await account_state(session, account, invoice, stamp)
    definition = account.terms["definition"]
    names = {row["service_id"]: row.get("service_name", "") for row in definition["components"]}
    result = {
        "id": str(account.id), "customer_id": str(account.customer_id), "revision": account.revision,
        "kind": account.kind, "plan_name": definition["name"], "plan_code": account.terms["plan_code"],
        "status": state["status"], "currency_code": account.currency_code,
        "started_on": account.started_on.isoformat() if account.started_on else None,
        "expires_on": state["expires_on"].isoformat() if state["expires_on"] else None,
        "paused_until": state["paused_until"].isoformat() if state["paused_until"] else None,
        "discount_percent": definition["discount_percent"],
        "eligible_here": str(branch_id) in state["eligible_branch_ids"],
        "eligible_branch_ids": state["eligible_branch_ids"], "selling_branch_id": str(account.selling_branch_id),
        "redeemable_value": str(state["redeemable_value"]),
        "components": [{"service_id": key, "service_name": names.get(key, ""), "remaining_quantity": row["quantity"]}
            for key, row in state["components"].items()],
        "pause_days_used": state["pause_days_used"],
        "rules": state["rules"].model_dump(mode="json"),
        "created_at": account.created_at.isoformat(),
    }
    auth = AuthorizationService(session)
    result["can_manage"] = account.status == "OPEN" and await auth.has_permission(current.organization_id, current.user_id, "MEMBERSHIP_MANAGE", branch_id=account.selling_branch_id)
    result["can_cancel"] = (account.status == "OPEN" and await auth.has_permission(current.organization_id, current.user_id, "MEMBERSHIP_CANCEL", branch_id=account.selling_branch_id)
        and await auth.has_permission(current.organization_id, current.user_id, "BILLING_REFUND", branch_id=account.selling_branch_id))
    result["can_override_branches"] = account.status == "OPEN" and state["rules"].member_branch_override_allowed and await auth.has_permission(current.organization_id,current.user_id,"MEMBERSHIP_MANAGE")
    # Other branches receive eligibility, not the original branch's collection history.
    if await auth.has_permission(current.organization_id, current.user_id, "BILLING_VIEW", branch_id=account.selling_branch_id):
        result["purchase_invoice"] = {
            "id": str(invoice.id), "branch_id": str(invoice.branch_id), "invoice_number": invoice.invoice_number,
            "total_amount": str(invoice.total_amount), "paid_amount": str(invoice.paid_amount),
            "credited_amount": str(invoice.credited_amount),
            "balance_due": str(invoice.total_amount - invoice.paid_amount - invoice.credited_amount),
        }
    return result

@router.post("/quote")
async def purchase_quote(request: PurchaseQuoteIn, current: CurrentUserContext = Depends(get_current_user_context),
                         session: AsyncSession = Depends(get_db_session)):
    return await quote_purchase(session, current, request.branch_id, request.customer_id, request.plan_id)

@router.get("/context")
async def account_context(current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    manifest=await AuthorizationService(session).get_access_manifest(current.organization_id,current.user_id)
    codes={"MEMBERSHIP_VIEW","MEMBERSHIP_SELL","MEMBERSHIP_REDEEM","MEMBERSHIP_MANAGE","MEMBERSHIP_CANCEL"}
    branches=await session.scalars(select(Branch).where(Branch.organization_id==current.organization_id,Branch.status=="ACTIVE").order_by(Branch.name,Branch.id))
    items=[]
    for branch in branches:
        granted=set(manifest["organization_grants"]) | set(manifest["branch_grants"].get(str(branch.id),[]))
        if not granted & codes:continue
        items.append({"id":str(branch.id),"name":branch.name,"currency_code":branch.currency_code,
            "can_sell": {"MEMBERSHIP_SELL","BILLING_CREATE"} <= granted and await workflow_enabled(session,current.organization_id,"MEMBERSHIP_SELL",branch.id)})
    if not items:raise HTTPException(403,"No branch is available for customer benefit access")
    return {"branches":items}

@router.get("")
async def customer_accounts(customer_id: UUID, branch_id: UUID, offset: int = Query(0, ge=0),
                            limit: int = Query(25, ge=1, le=100),
                            current: CurrentUserContext = Depends(get_current_user_context),
                            session: AsyncSession = Depends(get_db_session)):
    branch = await authorize_read(session, current, branch_id)
    statement = select(BenefitAccount).where(BenefitAccount.organization_id == current.organization_id,
        BenefitAccount.customer_id == customer_id, eligibility_clause(branch))
    total = await session.scalar(select(func.count()).select_from(statement.subquery()))
    accounts = (await session.scalars(statement.order_by(BenefitAccount.created_at.desc(), BenefitAccount.id)
        .offset(offset).limit(limit))).all()
    stamp = await session.scalar(select(func.clock_timestamp()))
    return {"items": [await account_document(session, current, item, branch_id, stamp) for item in accounts], "total": total}

@router.get("/{account_id}")
async def get_account(account_id: UUID, branch_id: UUID,
                      current: CurrentUserContext = Depends(get_current_user_context),
                      session: AsyncSession = Depends(get_db_session)):
    branch = await authorize_read(session, current, branch_id)
    account = await session.scalar(select(BenefitAccount).where(BenefitAccount.organization_id == current.organization_id,
        BenefitAccount.id == account_id, eligibility_clause(branch)))
    if account is None:
        raise HTTPException(404, "Customer benefit account not found in this branch")
    stamp = await session.scalar(select(func.clock_timestamp()))
    return await account_document(session, current, account, branch_id, stamp)

async def prepare_command(session, current, account_id, request, kind, permission="MEMBERSHIP_MANAGE", financial=False):
    account = await session.scalar(select(BenefitAccount).where(BenefitAccount.organization_id == current.organization_id,
        BenefitAccount.id == account_id))
    if account is None:
        raise HTTPException(404, "Customer benefit account not found")
    if not await AuthorizationService(session).has_permission(current.organization_id, current.user_id,
            permission, branch_id=account.selling_branch_id):
        raise HTTPException(403, "Customer benefit administration is required at the selling branch")
    digest, replay = await begin_command(session, current, account.selling_branch_id, request.idempotency_key,
        kind, account_id, request)
    if replay is not None:
        return account, None, None, None, digest, replay
    posting_stamp = None
    if financial:
        _, posting_stamp = await open_posting(session,current.organization_id,account.selling_branch_id)
    await session.execute(select(Customer.id).where(Customer.organization_id == current.organization_id,
        Customer.id == account.customer_id).with_for_update(read=not financial, key_share=True))
    account = await session.scalar(select(BenefitAccount).where(BenefitAccount.organization_id == current.organization_id,
        BenefitAccount.id == account_id).with_for_update().execution_options(populate_existing=True))
    if account.revision != request.expected_revision:
        raise HTTPException(409, "Customer benefits changed. Refresh and review before saving.")
    if account.status != "OPEN":
        raise HTTPException(409, "This benefit contract is cancelled")
    invoice = await session.scalar(select(Invoice).where(Invoice.organization_id == current.organization_id,
        Invoice.id == account.purchase_invoice_id).with_for_update().execution_options(populate_existing=True))
    stamp = posting_stamp or await session.scalar(select(func.clock_timestamp()))
    state = await account_state(session, account, invoice, stamp)
    return account, invoice, stamp, state, digest, None

async def complete_lifecycle(session, current, account, request, kind, stamp, digest, evidence):
    account.revision += 1
    evidence.details = {**evidence.details, "account_revision": account.revision}
    session.add(evidence)
    await session.flush()
    result = await account_document(session, current, account, account.selling_branch_id, stamp)
    result.pop("purchase_invoice",None)
    return await finish_command(session, current, account.selling_branch_id, request.idempotency_key,
        kind, digest, result, account.id, request.reason, domain="membership")

@router.post("/{account_id}/pause")
async def pause_account(account_id: UUID, request: PauseIn,
                        current: CurrentUserContext = Depends(get_current_user_context),
                        session: AsyncSession = Depends(get_db_session)):
    kind = "BENEFIT_PAUSED"
    account, invoice, stamp, state, digest, replay = await prepare_command(session, current, account_id, request, kind)
    if replay is not None:
        return replay
    if state["status"] != "ACTIVE":
        raise HTTPException(409, "Only an active, funded contract can be paused")
    prefix = "membership" if account.kind == "MEMBERSHIP" else "package"
    if not getattr(state["rules"], prefix + "_pause_allowed"):
        raise HTTPException(422, "Pauses are not allowed by this purchase's terms")
    interval = scheduled_pause(state["on_date"], request.days, state["pause_days_used"],
        getattr(state["rules"], prefix + "_pause_days_limit"))
    evidence = event(account, current, "PAUSED", "pause:" + str(request.idempotency_key), stamp,
        reason=request.reason, details={key: value.isoformat() for key, value in interval.items()})
    return await complete_lifecycle(session, current, account, request, kind, stamp, digest, evidence)

@router.post("/{account_id}/resume")
async def resume_account(account_id: UUID, request: ContractCommand,
                         current: CurrentUserContext = Depends(get_current_user_context),
                         session: AsyncSession = Depends(get_db_session)):
    kind = "BENEFIT_RESUMED"
    account, invoice, stamp, state, digest, replay = await prepare_command(session, current, account_id, request, kind)
    if replay is not None:
        return replay
    if state["paused_until"] is None:
        raise HTTPException(409, "This contract has no active pause")
    pause = await session.scalar(select(BenefitEvent).where(BenefitEvent.organization_id == current.organization_id,
        BenefitEvent.account_id == account.id, BenefitEvent.event_type == "PAUSED",
    ).order_by(BenefitEvent.created_at.desc(), BenefitEvent.id.desc()).limit(1))
    evidence = event(account, current, "RESUMED", "resume:" + str(pause.id), stamp,
        source_event_id=pause.id, reason=request.reason, details={"resumes_on": state["on_date"].isoformat()})
    return await complete_lifecycle(session, current, account, request, kind, stamp, digest, evidence)

@router.post("/{account_id}/branches")
async def override_branches(account_id: UUID, request: BranchExceptionIn,
                            current: CurrentUserContext = Depends(get_current_user_context),
                            session: AsyncSession = Depends(get_db_session)):
    if not await AuthorizationService(session).has_permission(current.organization_id, current.user_id, "MEMBERSHIP_MANAGE"):
        raise HTTPException(403, "An organization administrator must approve customer branch exceptions")
    kind = "BENEFIT_BRANCHES_CHANGED"
    account, invoice, stamp, state, digest, replay = await prepare_command(session, current, account_id, request, kind)
    if replay is not None:
        return replay
    if not state["rules"].member_branch_override_allowed:
        raise HTTPException(422, "Branch exceptions are not allowed by this purchase's terms")
    selected = set(request.eligible_branch_ids)
    branches = (await session.scalars(select(Branch).where(Branch.organization_id == current.organization_id,
        Branch.id.in_(selected), Branch.status == "ACTIVE", Branch.currency_code == account.currency_code,
    ).with_for_update(read=True))).all()
    if len(selected) != len(request.eligible_branch_ids) or len(branches) != len(selected):
        raise HTTPException(422, "Choose distinct active branches from this organization in the purchase currency")
    from app.modules.membership.services.purchases import validated_plan
    from app.modules.membership.services.plan_definitions import normalized_definition
    reviewed = validated_plan(account.terms["definition"])
    reviewed.eligible_branch_ids = list(selected)
    await normalized_definition(session,current,reviewed)
    evidence = event(account, current, "BRANCHES_OVERRIDDEN", "branches:" + str(request.idempotency_key), stamp,
        reason=request.reason, details={"eligible_branch_ids": sorted(str(value) for value in selected)})
    return await complete_lifecycle(session, current, account, request, kind, stamp, digest, evidence)


@router.get("/{account_id}/history")
async def account_history(account_id:UUID,branch_id:UUID,offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100),
        current:CurrentUserContext=Depends(get_current_user_context),session:AsyncSession=Depends(get_db_session)):
    branch=await authorize_read(session,current,branch_id)
    account=await session.scalar(select(BenefitAccount).where(BenefitAccount.organization_id==current.organization_id,
        BenefitAccount.id==account_id,eligibility_clause(branch)))
    if account is None:raise HTTPException(404,"Customer benefit account not found in this branch")
    statement=select(BenefitEvent).where(BenefitEvent.organization_id==current.organization_id,
        BenefitEvent.account_id==account_id,BenefitEvent.branch_id==branch_id)
    total=await session.scalar(select(func.count()).select_from(statement.subquery()))
    entries=await session.scalars(statement.order_by(BenefitEvent.created_at.desc(),BenefitEvent.id).offset(offset).limit(limit))
    return {"total":total,"items":[{"id":str(row.id),"event_type":row.event_type,"quantity_delta":row.quantity_delta,
        "reason":row.reason,"created_at":row.created_at.isoformat(),"net_value":str(row.net_value),"tax_value":str(row.tax_value),
        "invoice_id":str(row.invoice_id) if row.invoice_id else None} for row in entries]}
