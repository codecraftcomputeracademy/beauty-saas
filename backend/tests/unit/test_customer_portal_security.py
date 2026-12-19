from datetime import datetime, timedelta, timezone
from uuid import uuid4
from types import SimpleNamespace
from unittest.mock import AsyncMock

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.dialects import postgresql

from app.core.security import create_access_token, decode_access_token
from app.modules.customer.portal.security import (CustomerPrincipal, login_key, create_portal_token,
    decode_portal_token, new_recovery_code, recovery_digest, proof_digest, matches)
from app.modules.customer.portal.dependencies import current_customer
from app.modules.customer.portal.schemas import ActivationInput, PasswordResetInput


def principal():
    return CustomerPrincipal(uuid4(), uuid4(), uuid4(), uuid4())


def test_staff_and_customer_credentials_are_not_interchangeable():
    p = principal()
    expires = datetime.now(timezone.utc) + timedelta(minutes=5)
    customer_token = create_portal_token(p, expires)
    staff_token = create_access_token(p.account_id, p.organization_id, p.session_id, expires)
    assert decode_portal_token(customer_token) == p
    with pytest.raises(jwt.PyJWTError):
        decode_access_token(customer_token)
    with pytest.raises(jwt.PyJWTError):
        decode_portal_token(staff_token)
    assert not hasattr(p, "user_id")


def test_expired_customer_token_is_rejected():
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_portal_token(create_portal_token(principal(), datetime.now(timezone.utc) - timedelta(seconds=1)))


def test_recovery_proof_is_tenant_account_and_purpose_bound():
    p = principal()
    code = new_recovery_code()
    digest = recovery_digest(p.organization_id, p.account_id, code)
    assert matches(digest, recovery_digest(p.organization_id, p.account_id, code.lower().replace("-", " ")))
    assert not matches(digest, recovery_digest(uuid4(), p.account_id, code))
    assert not matches(digest, recovery_digest(p.organization_id, uuid4(), code))
    assert not matches(digest, proof_digest("ACTIVATE", p.organization_id, p.account_id, code))
    assert not matches(digest, recovery_digest(p.organization_id, p.account_id, "wrong"))
    assert code not in digest


@pytest.mark.parametrize("value,expected", [
    ("+91 (98765) 43210", "919876543210"), ("0091 9876543210", "919876543210"),
    ("98765-43210", "9876543210"), (" Family.Member_2 ", "family.member_2"),
])
def test_stable_login_normalization(value, expected):
    assert login_key(value) == expected


@pytest.mark.parametrize("value", ["", "123", "a@b.com", "a", "123family", "\u202eevil"])
def test_invalid_login_identity_is_rejected(value):
    with pytest.raises(ValueError):
        login_key(value)


@pytest.mark.asyncio
async def test_customer_session_rejects_another_tenant_before_query():
    p = principal()
    db = AsyncMock()
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=create_portal_token(p, datetime.now(timezone.utc) + timedelta(minutes=5)))
    with pytest.raises(HTTPException) as exc:
        await current_customer(credentials, SimpleNamespace(id=uuid4()), db)
    assert exc.value.status_code == 401
    db.scalar.assert_not_awaited()


@pytest.mark.asyncio
async def test_customer_dependency_requires_current_database_session_and_active_identity():
    p = principal()
    db = AsyncMock()
    db.scalar.return_value = None
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=create_portal_token(p, datetime.now(timezone.utc) + timedelta(minutes=5)))
    with pytest.raises(HTTPException) as exc:
        await current_customer(credentials, SimpleNamespace(id=p.organization_id), db)
    assert exc.value.status_code == 401
    query = str(db.scalar.call_args.args[0].compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    for required in ["customer_portal_sessions.generation = customer_portal_accounts.generation",
        "customer_portal_sessions.expires_at > now()", "customers.status = 'ACTIVE'",
        "customer_portal_accounts.status = 'ACTIVE'", "customers.merged_into_customer_id IS NULL"]:
        assert required in query
    for identifier in (p.organization_id, p.account_id, p.customer_id, p.session_id):
        assert str(identifier) in query


def test_recovery_and_activation_do_not_accept_blank_passwords_or_unknown_authority():
    values = {"account_id": uuid4(), "challenge_id": uuid4(), "token": "x" * 43, "password": " " * 12}
    with pytest.raises(ValueError):
        PasswordResetInput(**values)
    with pytest.raises(ValueError):
        ActivationInput(**values, username="9876543210")
    values["password"] = "a long personal password"
    with pytest.raises(ValueError):
        PasswordResetInput(**values, customer_id=uuid4())
    parsed = PasswordResetInput(**values)
    assert values["token"] not in repr(parsed)
    assert values["password"] not in repr(parsed)


@pytest.mark.asyncio
@pytest.mark.parametrize("constraint,expected_conflict", [("uq_portal_username", True), ("another_invariant", False)])
async def test_activation_handles_unique_login_failure_during_autoflush(monkeypatch, constraint, expected_conflict):
    from sqlalchemy.exc import IntegrityError
    from app.modules.customer.portal import api
    class DriverError(Exception):
        sqlstate = "23505"
    failure = IntegrityError("redacted", {}, DriverError(constraint))
    db = AsyncMock()
    account = SimpleNamespace(status="INVITED", username=None)
    monkeypatch.setattr(api, "budget", AsyncMock())
    monkeypatch.setattr(api, "locked_account", AsyncMock(return_value=(None, account)))
    monkeypatch.setattr(api, "checked_challenge", AsyncMock(return_value=object()))
    monkeypatch.setattr(api, "establish_password", AsyncMock(side_effect=failure))
    body = ActivationInput(account_id=uuid4(), challenge_id=uuid4(), token="x"*43,
        username="9876543210", password="a personal password")
    with pytest.raises(HTTPException if expected_conflict else IntegrityError) as exc:
        await api.activate(body, object(), SimpleNamespace(id=uuid4()), db)
    if expected_conflict:
        assert exc.value.status_code == 409
    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_access_status_response_explicitly_loads_server_timestamp(monkeypatch):
    from app.modules.customer.portal import staff
    from app.modules.customer.portal.schemas import PortalStatusInput
    account = SimpleNamespace(status="DISABLED", password_hash="existing", generation=2)
    current = SimpleNamespace(organization_id=uuid4(), user_id=uuid4())
    db = AsyncMock()
    ready = []
    async def refresh(row):
        assert db.commit.await_count == 1
        assert row is account
        ready.append(True)
    db.refresh.side_effect = refresh
    monkeypatch.setattr(staff, "budget", AsyncMock())
    monkeypatch.setattr(staff, "reauthenticate_staff", AsyncMock())
    monkeypatch.setattr(staff, "reviewed", AsyncMock(return_value=account))
    monkeypatch.setattr(staff, "invalidate", AsyncMock())
    monkeypatch.setattr(staff, "audit", lambda *a, **k: None)
    def serialize(row):
        assert ready, "updated_at must be loaded before response serialization"
        return {"status": row.status}
    monkeypatch.setattr(staff, "view", serialize)
    body = PortalStatusInput(status="ACTIVE", expected_generation=2, reason="Reviewed return", actor_password="staff")
    assert await staff.status(uuid4(), body, object(), current, db) == {"status": "ACTIVE"}
