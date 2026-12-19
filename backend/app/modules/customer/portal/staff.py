"""Explicit organization-level customer access administration."""
from datetime import datetime, timezone
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from app.core.dependencies import get_current_user_context, get_db_session, require_permission
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.customer.services.lifecycle import customer_record, check_version
from .dependencies import portal_enabled
from .schemas import StaffAccessInput, StaffRecoveryApproval, InPersonRecoveryInput, PortalStatusInput
from .service import (Account, Challenge, audit, budget, locked_account, invalidate, new_challenge,
    challenge_result, reauthenticate_staff)

router = APIRouter(prefix="/customers", tags=["Customer access administration"], dependencies=[Depends(portal_enabled)])
manage = [Depends(require_permission("CUSTOMER_ACCESS_MANAGE"))]
recover = [Depends(require_permission("CUSTOMER_ACCESS_RECOVER"))]


async def read_access(current=Depends(get_current_user_context), session=Depends(get_db_session)):
    auth = AuthorizationService(session)
    for code in ("CUSTOMER_ACCESS_MANAGE", "CUSTOMER_ACCESS_RECOVER"):
        if await auth.has_permission(current.organization_id, current.user_id, code):
            return
    raise HTTPException(403, "Permission denied")


def view(account):
    if account is None:
        return {"status": "NOT_INVITED", "generation": None, "username": None}
    return {"status": account.status, "generation": account.generation, "username": account.username,
        "updated_at": account.updated_at}


@router.get("/{customer_id}/portal-account", dependencies=[Depends(read_access)])
async def access(customer_id: UUID, current=Depends(get_current_user_context), session=Depends(get_db_session)):
    customer = await customer_record(session, current.organization_id, customer_id)
    account = await session.scalar(select(Account).where(Account.organization_id == current.organization_id, Account.customer_id == customer_id))
    return {**view(account), "customer_updated_at": customer.updated_at}


@router.post("/{customer_id}/portal-account/invitation", dependencies=manage)
async def invite(customer_id: UUID, body: StaffAccessInput, request: Request,
    current=Depends(get_current_user_context), session=Depends(get_db_session)):
    await budget(session, request, "invitation", current.user_id)
    customer, account = await locked_account(session, current.organization_id, customer_id=customer_id)
    check_version(customer.updated_at, body.expected_customer_updated_at)
    if account is None:
        account = Account(id=uuid4(), organization_id=current.organization_id, customer_id=customer_id,
            created_by_user_id=current.user_id, status="INVITED", generation=1)
        session.add(account)
        await session.flush()
    elif account.password_hash is not None or account.status == "DISABLED":
        raise HTTPException(409, "Existing access requires the controlled recovery or status workflow")
    else:
        await invalidate(session, account)
    challenge, token = await new_challenge(session, account, "ACTIVATE", staff_id=current.user_id, reason=body.reason, approved=True)
    audit(session, account, "CUSTOMER_INVITATION_ISSUED", staff_id=current.user_id, reason=body.reason)
    await session.commit()
    return challenge_result(account, challenge, token)


@router.get("/{customer_id}/portal-account/recovery", dependencies=recover)
async def recovery_requests(customer_id: UUID, current=Depends(get_current_user_context), session=Depends(get_db_session)):
    _, account = await locked_account(session, current.organization_id, customer_id=customer_id)
    if account is None:
        return {"generation": None, "items": []}
    rows = (await session.scalars(select(Challenge).where(Challenge.organization_id == current.organization_id,
        Challenge.account_id == account.id, Challenge.generation == account.generation,
        Challenge.kind == "REMOTE_RECOVERY", Challenge.status == "PENDING_APPROVAL",
        Challenge.expires_at > datetime.now(timezone.utc)).order_by(Challenge.created_at.desc()).limit(20))).all()
    return {"generation": account.generation, "items": [
        {"id": x.id, "created_at": x.created_at, "expires_at": x.expires_at, "proof": "SAVED_RECOVERY_CODE"} for x in rows]}


async def reviewed(session, current, customer_id, generation, *, active_customer=True):
    _, account = await locked_account(session, current.organization_id, customer_id=customer_id, active_customer=active_customer)
    if account is None:
        raise HTTPException(404, "Customer access not found")
    if account.generation != generation:
        raise HTTPException(409, "Customer access changed. Reload and review before continuing.")
    return account


@router.post("/{customer_id}/portal-account/recovery/{challenge_id}/approve", dependencies=recover)
async def approve(customer_id: UUID, challenge_id: UUID, body: StaffRecoveryApproval, request: Request,
    current=Depends(get_current_user_context), session=Depends(get_db_session)):
    await budget(session, request, "staff-reauth", current.user_id)
    await reauthenticate_staff(session, current, body.actor_password.get_secret_value())
    account = await reviewed(session, current, customer_id, body.expected_generation)
    challenge = await session.scalar(select(Challenge).where(Challenge.id == challenge_id,
        Challenge.account_id == account.id, Challenge.organization_id == current.organization_id).with_for_update())
    if (account.status != "ACTIVE" or challenge is None or challenge.kind != "REMOTE_RECOVERY"
        or challenge.status != "PENDING_APPROVAL" or challenge.generation != account.generation
        or challenge.expires_at <= datetime.now(timezone.utc)):
        raise HTTPException(409, "Recovery request is expired or no longer awaiting approval")
    challenge.status = "APPROVED"
    challenge.approved_by_user_id = current.user_id
    challenge.reason = body.reason
    audit(session, account, "CUSTOMER_RECOVERY_APPROVED", staff_id=current.user_id, reason=body.reason,
        details={"challenge_id": str(challenge.id), "proof": "SAVED_RECOVERY_CODE"})
    await session.commit()
    return {"status": "APPROVED", "message": "Customer must complete recovery using their private pending request."}


@router.post("/{customer_id}/portal-account/recovery-in-person", dependencies=recover)
async def in_person(customer_id: UUID, body: InPersonRecoveryInput, request: Request,
    current=Depends(get_current_user_context), session=Depends(get_db_session)):
    await budget(session, request, "staff-reauth", current.user_id)
    await reauthenticate_staff(session, current, body.actor_password.get_secret_value())
    if not body.identity_verified_in_person:
        raise HTTPException(422, "Confirm that identity was verified in person")
    account = await reviewed(session, current, customer_id, body.expected_generation)
    if account.status != "ACTIVE":
        raise HTTPException(409, "Recovery requires active customer access")
    await invalidate(session, account)
    challenge, token = await new_challenge(session, account, "IN_PERSON_RECOVERY",
        staff_id=current.user_id, reason=body.reason, approved=True)
    audit(session, account, "CUSTOMER_IN_PERSON_RECOVERY_ISSUED", staff_id=current.user_id, reason=body.reason)
    await session.commit()
    return challenge_result(account, challenge, token)


@router.patch("/{customer_id}/portal-account/status", dependencies=recover)
async def status(customer_id: UUID, body: PortalStatusInput, request: Request,
    current=Depends(get_current_user_context), session=Depends(get_db_session)):
    await budget(session, request, "staff-reauth", current.user_id)
    await reauthenticate_staff(session, current, body.actor_password.get_secret_value())
    account = await reviewed(session, current, customer_id, body.expected_generation, active_customer=body.status == "ACTIVE")
    account.status = "INVITED" if body.status == "ACTIVE" and not account.password_hash else body.status
    await invalidate(session, account)
    audit(session, account, "CUSTOMER_ACCESS_STATUS_CHANGED", staff_id=current.user_id, reason=body.reason, details={"status": body.status})
    await session.commit()
    # SQL-generated updated_at is expired by UPDATE even with expire_on_commit=False.
    # Load it explicitly; response serialization must never issue implicit async IO.
    await session.refresh(account)
    return view(account)
