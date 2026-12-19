"""Customer-only entry points. No request can supply another customer identity."""
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import Field, SecretStr, field_validator
from sqlalchemy import select, delete, update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from app.core.dependencies import get_db_session
from app.core.security import hash_password, verify_password
from app.modules.customer.models.customer import Customer
from .dependencies import current_customer, portal_organization, authentication_error
from .schemas import ActivationInput, InvitationProofInput, LoginInput, RemoteRecoveryInput, PasswordResetInput, PortalInput
from .security import login_key, matches, recovery_digest, new_recovery_code
from .service import (Account, Session, Challenge, DUMMY_HASH, budget, audit, locked_account, invalidate,
    new_challenge, challenge_result, checked_challenge, establish_password, create_session, recheck_session)

router = APIRouter(prefix="/portal", tags=["Customer access"])


@router.get("/context")
async def context(org=Depends(portal_organization)):
    return {"organization_name": org.name, "invitation_required": True, "payment_mode": "AT_SALON"}


@router.post("/activate")
async def activate(body: ActivationInput, request: Request, org=Depends(portal_organization), session=Depends(get_db_session)):
    await budget(session, request, "activate", body.account_id)
    _, account = await locked_account(session, org.id, account_id=body.account_id)
    if account is None or account.status != "INVITED":
        raise HTTPException(400, "Invitation is invalid or already used")
    challenge = await checked_challenge(session, account, body.challenge_id, body.token.get_secret_value(), {"ACTIVATE"})
    try:
        # invalidate() deliberately flushes the credential change before
        # revoking old proofs. Catch unique-login conflicts at that flush too.
        account.username = body.username
        code = await establish_password(session, account, challenge, body.password.get_secret_value())
        audit(session, account, "CUSTOMER_ACCESS_ACTIVATED", customer_actor=True)
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505" and "uq_portal_username" in str(exc.orig):
            raise HTTPException(409, "That login is unavailable. If the number is shared, choose a unique username.") from exc
        raise
    return {"username": account.username, "recovery_code": code, "message": "Save this recovery code privately. Sign in with your chosen password."}


@router.post("/invitation/preview")
async def preview_invitation(body: InvitationProofInput, request: Request, org=Depends(portal_organization), session=Depends(get_db_session)):
    from app.modules.customer.models.customer_contact_point import CustomerContactPoint
    from app.modules.customer.models.contact_point import ContactPoint
    await budget(session, request, "invite-preview", body.account_id)
    customer, account = await locked_account(session, org.id, account_id=body.account_id)
    if account is None or account.status != "INVITED":
        raise HTTPException(400, "Invitation is invalid or already used")
    await checked_challenge(session, account, body.challenge_id, body.token.get_secret_value(), {"ACTIVATE"})
    phone = await session.scalar(select(ContactPoint.normalized_value).join(CustomerContactPoint,
        (ContactPoint.id == CustomerContactPoint.contact_point_id) &
        (ContactPoint.organization_id == CustomerContactPoint.organization_id)).where(
        CustomerContactPoint.organization_id == org.id, CustomerContactPoint.customer_id == customer.id,
        ContactPoint.contact_type == "PHONE", ContactPoint.status == "ACTIVE"
    ).order_by(CustomerContactPoint.is_primary.desc(), ContactPoint.id).limit(1))
    try:
        suggested = login_key(phone) if phone else ""
    except ValueError:
        suggested = ""
    return {"display_name": customer.display_name or customer.first_name, "suggested_username": suggested}


@router.post("/login")
async def login(body: LoginInput, request: Request, org=Depends(portal_organization), session=Depends(get_db_session)):
    try:
        username = login_key(body.username)
    except ValueError:
        username = "invalid-login"
    await budget(session, request, "login", username)
    account_id = await session.scalar(select(Account.id).where(Account.organization_id == org.id, Account.username == username))
    account = customer = None
    if account_id:
        customer, account = await locked_account(session, org.id, account_id=account_id, active_customer=False)
    usable = bool(account and account.status == "ACTIVE" and customer.status == "ACTIVE")
    valid = await run_in_threadpool(verify_password, body.password.get_secret_value(), account.password_hash if usable else DUMMY_HASH)
    if not usable or not valid:
        raise authentication_error()
    result = await create_session(session, account)
    audit(session, account, "CUSTOMER_SESSION_STARTED", customer_actor=True)
    await session.commit()
    return result


@router.post("/logout", status_code=204)
async def logout(current=Depends(current_customer), session=Depends(get_db_session)):
    _, account = await locked_account(session, current.organization_id, account_id=current.account_id)
    await session.execute(delete(Session).where(Session.id == current.session_id,
        Session.organization_id == current.organization_id, Session.account_id == account.id))
    audit(session, account, "CUSTOMER_SESSION_LOGOUT", customer_actor=True)
    await session.commit()
    return Response(status_code=204)


@router.get("/me")
async def me(current=Depends(current_customer), session=Depends(get_db_session)):
    customer = await session.scalar(select(Customer).where(Customer.id == current.customer_id, Customer.organization_id == current.organization_id))
    account = await session.scalar(select(Account).where(Account.id == current.account_id, Account.organization_id == current.organization_id))
    return {"account_id": str(current.account_id), "display_name": customer.display_name or " ".join(filter(None, [customer.first_name, customer.last_name])),
        "username": account.username, "recovery_email": account.recovery_email,
        "recovery_email_verified": account.recovery_email_verified_at is not None, "payment_mode": "AT_SALON"}


@router.post("/recovery/request")
async def request_recovery(body: RemoteRecoveryInput, request: Request, org=Depends(portal_organization), session=Depends(get_db_session)):
    try:
        username = login_key(body.username)
    except ValueError:
        username = "invalid-login"
    await budget(session, request, "recovery", username)
    account_id = await session.scalar(select(Account.id).where(Account.organization_id == org.id, Account.username == username))
    account = None
    if account_id:
        _, account = await locked_account(session, org.id, account_id=account_id, active_customer=False)
    digest = recovery_digest(org.id, account_id or uuid4(), body.recovery_code.get_secret_value())
    if not matches(account.recovery_code_hash if account else None, digest) or account.status != "ACTIVE":
        raise HTTPException(400, "Login and recovery proof could not be verified. Contact the salon for in-person assistance.")
    # A saved code proves possession but does not authorize a password reset by itself.
    await session.execute(update(Challenge).where(Challenge.account_id == account.id, Challenge.organization_id == org.id,
        Challenge.kind == "REMOTE_RECOVERY", Challenge.status.in_(["PENDING_APPROVAL", "APPROVED"])).values(status="REVOKED"))
    challenge, token = await new_challenge(session, account, "REMOTE_RECOVERY")
    audit(session, account, "CUSTOMER_RECOVERY_REQUESTED", customer_actor=True, details={"challenge_id": str(challenge.id)})
    await session.commit()
    return challenge_result(account, challenge, token)


@router.post("/recovery/complete")
async def complete_recovery(body: PasswordResetInput, request: Request, org=Depends(portal_organization), session=Depends(get_db_session)):
    await budget(session, request, "reset", body.account_id)
    _, account = await locked_account(session, org.id, account_id=body.account_id)
    if account is None or account.status != "ACTIVE":
        raise HTTPException(400, "Customer recovery is unavailable")
    challenge = await checked_challenge(session, account, body.challenge_id, body.token.get_secret_value(),
        {"REMOTE_RECOVERY", "IN_PERSON_RECOVERY", "EMAIL_RESET"})
    code = await establish_password(session, account, challenge, body.password.get_secret_value())
    audit(session, account, "CUSTOMER_PASSWORD_RECOVERED", customer_actor=True,
        details={"method": challenge.kind, "approved_by_user_id": str(challenge.approved_by_user_id) if challenge.approved_by_user_id else None})
    await session.commit()
    return {"recovery_code": code, "message": "Password updated. All previous sessions and recovery codes are revoked."}


class ReauthenticateInput(PortalInput):
    password: SecretStr = Field(min_length=1, max_length=128)


class ChangePasswordInput(ReauthenticateInput):
    new_password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def nonblank(cls, value):
        if not value.get_secret_value().strip():
            raise ValueError("Choose a password containing non-space characters")
        return value


@router.post("/password")
async def change_password(body: ChangePasswordInput, request: Request, current=Depends(current_customer), session=Depends(get_db_session)):
    await budget(session, request, "reauth", current.account_id)
    _, account = await locked_account(session, current.organization_id, account_id=current.account_id)
    await recheck_session(session, current, account)
    if not await run_in_threadpool(verify_password, body.password.get_secret_value(), account.password_hash):
        raise authentication_error()
    code = new_recovery_code()
    account.password_hash = await run_in_threadpool(hash_password, body.new_password.get_secret_value())
    account.recovery_code_hash = recovery_digest(account.organization_id, account.id, code)
    await invalidate(session, account)
    audit(session, account, "CUSTOMER_PASSWORD_CHANGED", customer_actor=True)
    await session.commit()
    return {"recovery_code": code, "message": "Password changed. Save the replacement recovery code and sign in again. All previous sessions are revoked."}


@router.post("/recovery-code")
async def rotate_code(body: ReauthenticateInput, request: Request, current=Depends(current_customer), session=Depends(get_db_session)):
    await budget(session, request, "reauth", current.account_id)
    _, account = await locked_account(session, current.organization_id, account_id=current.account_id)
    await recheck_session(session, current, account)
    if not await run_in_threadpool(verify_password, body.password.get_secret_value(), account.password_hash):
        raise authentication_error()
    code = new_recovery_code()
    account.recovery_code_hash = recovery_digest(account.organization_id, account.id, code)
    await invalidate(session, account)
    audit(session, account, "CUSTOMER_RECOVERY_CODE_ROTATED", customer_actor=True)
    await session.commit()
    return {"recovery_code": code, "message": "Save this replacement code, then sign in again. Earlier sessions and codes are revoked."}
