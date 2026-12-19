"""Atomic credential transitions. Lock order: Customer, account, challenge."""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select, delete, update, func
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.request_context import request_correlation
from app.core.security import hash_password, verify_password
from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
from app.modules.customer.models.portal_account import CustomerPortalAccount as Account, CustomerPortalSession as Session, CustomerPortalChallenge as Challenge
from app.modules.customer.services.lifecycle import customer_record
from app.modules.identity.models.user import User
from app.modules.identity.services.login_limits import consume, LoginRateLimit
from .dependencies import authentication_error
from .security import proof_digest, new_token, new_recovery_code, recovery_digest, CustomerPrincipal, create_portal_token

DUMMY_HASH = hash_password("not-a-customer-password-" + new_token())


async def budget(session, request, action, identifier):
    peer = request.client.host if request.client else "unknown"
    try:
        await consume(session, ["portal", "peer", peer], settings.login_peer_limit)
        await consume(session, ["portal", action, request.url.hostname, str(identifier).lower()], settings.login_account_limit)
        await session.commit()
    except LoginRateLimit as exc:
        raise HTTPException(429, "Too many attempts. Try again later.", headers={"Retry-After": str(exc.retry_after)}) from exc


def audit(session, account, action, *, staff_id=None, customer_actor=False, reason=None, details=None):
    session.add(ConfigurationAuditEvent(
        organization_id=account.organization_id, actor_user_id=staff_id,
        actor_customer_account_id=account.id if customer_actor else None,
        action=action, scope_type="ORGANIZATION", subject_key=str(account.id),
        reason=reason, details={"domain": "customer_access", "request_id": request_correlation.get(), **(details or {})},
    ))


async def locked_account(session, org_id, *, account_id=None, customer_id=None, active_customer=True):
    if customer_id is None:
        customer_id = await session.scalar(select(Account.customer_id).where(
            Account.id == account_id, Account.organization_id == org_id))
        if customer_id is None:
            raise authentication_error()
    customer = await customer_record(session, org_id, customer_id, lock=True, editable=True)
    if active_customer and customer.status != "ACTIVE":
        raise HTTPException(409, "Customer access requires an active customer")
    query = select(Account).where(Account.organization_id == org_id, Account.customer_id == customer_id)
    if account_id is not None:
        query = query.where(Account.id == account_id)
    account = await session.scalar(query.with_for_update().execution_options(populate_existing=True))
    return customer, account


async def invalidate(session, account, *, except_challenge_id=None):
    account.generation += 1
    await session.execute(delete(Session).where(Session.organization_id == account.organization_id, Session.account_id == account.id))
    statement = update(Challenge).where(
        Challenge.organization_id == account.organization_id, Challenge.account_id == account.id,
        Challenge.status.in_(["APPROVED", "PENDING_APPROVAL"]),
    )
    if except_challenge_id is not None:
        statement = statement.where(Challenge.id != except_challenge_id)
    await session.execute(statement.values(status="REVOKED"))


async def disable_for_customer(session, organization_id, customer_id, actor_id):
    # Customer row is already locked by the lifecycle mutation.
    account = await session.scalar(select(Account).where(Account.organization_id == organization_id,
        Account.customer_id == customer_id).with_for_update().execution_options(populate_existing=True))
    if account is not None:
        if account.status != "DISABLED":
            account.status = "DISABLED"
            await invalidate(session, account)
        audit(session, account, "CUSTOMER_ACCESS_DISABLED", staff_id=actor_id, reason="Customer deactivated")


async def new_challenge(session, account, kind, *, staff_id=None, reason=None, approved=False, email=None):
    token = new_token()
    challenge = Challenge(
        id=uuid4(), organization_id=account.organization_id, account_id=account.id, kind=kind,
        status="APPROVED" if approved else "PENDING_APPROVAL", generation=account.generation,
        token_hash=proof_digest(kind, account.organization_id, account.id, token),
        requested_by_user_id=staff_id, approved_by_user_id=staff_id if approved else None,
        reason=reason, email_target=email,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=30 if kind == "ACTIVATE" else 15),
    )
    session.add(challenge)
    await session.flush()
    return challenge, token


def challenge_result(account, challenge, token):
    return {"account_id": account.id, "challenge_id": challenge.id, "token": token,
        "expires_at": challenge.expires_at, "status": challenge.status}


async def checked_challenge(session, account, challenge_id, raw_token, kinds):
    from .security import matches
    challenge = await session.scalar(select(Challenge).where(
        Challenge.id == challenge_id, Challenge.organization_id == account.organization_id,
        Challenge.account_id == account.id,
    ).with_for_update().execution_options(populate_existing=True))
    if (challenge is None or challenge.kind not in kinds or challenge.generation != account.generation
        or challenge.status != "APPROVED" or challenge.expires_at <= datetime.now(timezone.utc)
        or not matches(challenge.token_hash, proof_digest(challenge.kind, account.organization_id, account.id, raw_token))):
        raise HTTPException(400, "This link is invalid, expired, used or still awaiting approval")
    return challenge


async def establish_password(session, account, challenge, password):
    code = new_recovery_code()
    account.password_hash = await run_in_threadpool(hash_password, password)
    account.recovery_code_hash = recovery_digest(account.organization_id, account.id, code)
    account.status = "ACTIVE"
    await invalidate(session, account, except_challenge_id=challenge.id)
    challenge.status = "CONSUMED"
    challenge.consumed_at = datetime.now(timezone.utc)
    return code


async def create_session(session, account):
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_access_token_expire_minutes)
    row = Session(id=uuid4(), organization_id=account.organization_id, account_id=account.id,
        generation=account.generation, expires_at=expires_at)
    session.add(row)
    current = CustomerPrincipal(account.organization_id, account.customer_id, account.id, row.id)
    return {"access_token": create_portal_token(current, expires_at), "token_type": "bearer", "expires_at": expires_at}


async def reauthenticate_staff(session, current, password):
    actor = await session.scalar(select(User).where(User.organization_id == current.organization_id, User.id == current.user_id))
    valid = await run_in_threadpool(verify_password, password, actor.password_hash if actor else DUMMY_HASH)
    if not actor or actor.status != "ACTIVE" or not valid:
        raise HTTPException(403, "Staff reauthentication failed")


async def recheck_session(session, current, account):
    if account is None or account.status != "ACTIVE" or not await session.scalar(select(Session.id).where(
        Session.id == current.session_id, Session.account_id == account.id,
        Session.organization_id == current.organization_id, Session.generation == account.generation,
        Session.expires_at > func.now(),
    )):
        raise authentication_error()
