from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, SecretStr, field_validator
from sqlalchemy import select, update
from datetime import datetime, timezone
from uuid import UUID
from starlette.concurrency import run_in_threadpool
import logging

from app.core.dependencies import get_db_session
from app.core.security import verify_password
from app.modules.customer.services.contact_service import normalize_contact
from .dependencies import current_customer, portal_organization, authentication_error
from .schemas import PortalInput
from .security import login_key
from .service import (Account, Challenge, budget, locked_account, recheck_session, new_challenge,
    checked_challenge, invalidate, audit)
from . import mail

router = APIRouter(prefix="/portal", tags=["Customer recovery email"])


class EmailInput(PortalInput):
    email: str = Field(min_length=3, max_length=320)
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        return normalize_contact("EMAIL", value)


class VerifyEmailInput(PortalInput):
    account_id: UUID
    challenge_id: UUID
    token: SecretStr = Field(min_length=32, max_length=100)


class EmailResetInput(PortalInput):
    username: str = Field(min_length=1, max_length=80)


@router.post("/recovery-email")
async def request_email(body: EmailInput, request: Request, current=Depends(current_customer), session=Depends(get_db_session)):
    if not mail.configured():
        raise HTTPException(503, "Verified-email delivery is not configured. Your saved code and staff-assisted recovery remain available.")
    await budget(session, request, "reauth", current.account_id)
    _, account = await locked_account(session, current.organization_id, account_id=current.account_id)
    await recheck_session(session, current, account)
    if not await run_in_threadpool(verify_password, body.password.get_secret_value(), account.password_hash):
        raise authentication_error()
    await session.execute(update(Challenge).where(Challenge.organization_id == account.organization_id,
        Challenge.account_id == account.id, Challenge.kind == "EMAIL_VERIFY",
        Challenge.status == "APPROVED").values(status="REVOKED"))
    challenge, token = await new_challenge(session, account, "EMAIL_VERIFY", approved=True, email=body.email)
    try:
        await mail.deliver(body.email, "recovery email verification", account, challenge, token)
    except Exception:
        await session.rollback()
        logging.getLogger(__name__).warning("customer_security_mail_failed")
        raise HTTPException(503, "Email delivery failed. Your existing recovery options have not changed.") from None
    audit(session, account, "CUSTOMER_EMAIL_VERIFICATION_REQUESTED", customer_actor=True)
    await session.commit()
    return {"message": "Check that address and paste the verification text here. Your existing recovery address is unchanged until verified."}


@router.post("/recovery-email/verify")
async def verify_email(body: VerifyEmailInput, request: Request, current=Depends(current_customer), session=Depends(get_db_session)):
    await budget(session, request, "email-verify", current.account_id)
    if body.account_id != current.account_id:
        raise HTTPException(400, "Verification does not belong to this customer access account")
    _, account = await locked_account(session, current.organization_id, account_id=current.account_id)
    await recheck_session(session, current, account)
    challenge = await checked_challenge(session, account, body.challenge_id, body.token.get_secret_value(), {"EMAIL_VERIFY"})
    account.recovery_email = challenge.email_target
    account.recovery_email_verified_at = datetime.now(timezone.utc)
    await invalidate(session, account, except_challenge_id=challenge.id)
    challenge.status = "CONSUMED"
    challenge.consumed_at = datetime.now(timezone.utc)
    audit(session, account, "CUSTOMER_RECOVERY_EMAIL_VERIFIED", customer_actor=True)
    await session.commit()
    return {"message": "Recovery email verified. Sign in again; earlier sessions and pending recovery requests are revoked."}


@router.post("/recovery/email")
async def request_email_reset(body: EmailResetInput, request: Request, org=Depends(portal_organization), session=Depends(get_db_session)):
    if not mail.configured():
        raise HTTPException(503, "Verified-email recovery is not configured. Use your saved recovery code or contact the salon.")
    try:
        username = login_key(body.username)
    except ValueError:
        username = "invalid-login"
    await budget(session, request, "email-reset", username)
    account_id = await session.scalar(select(Account.id).where(Account.organization_id == org.id, Account.username == username))
    if account_id:
        customer, account = await locked_account(session, org.id, account_id=account_id, active_customer=False)
        if account.status == "ACTIVE" and customer.status == "ACTIVE" and account.recovery_email_verified_at:
            await session.execute(update(Challenge).where(Challenge.organization_id == org.id,
                Challenge.account_id == account.id, Challenge.kind == "EMAIL_RESET",
                Challenge.status == "APPROVED").values(status="REVOKED"))
            challenge, token = await new_challenge(session, account, "EMAIL_RESET", approved=True, email=account.recovery_email)
            try:
                await mail.deliver(account.recovery_email, "password recovery", account, challenge, token)
            except Exception:
                await session.rollback()
                logging.getLogger(__name__).warning("customer_security_mail_failed")
            else:
                audit(session, account, "CUSTOMER_EMAIL_RESET_REQUESTED")
                await session.commit()
    return {"message": "If that login has a verified recovery email, recovery instructions have been sent. Otherwise use your saved code or contact the salon."}
