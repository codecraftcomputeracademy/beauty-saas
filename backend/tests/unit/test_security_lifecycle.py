from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.security import create_access_token, decode_access_token
from main import app


def claims():
    user, tenant, session = uuid4(), uuid4(), uuid4()
    token = create_access_token(user, tenant, session, datetime.now(timezone.utc) + timedelta(minutes=5))
    return decode_access_token(token)


@pytest.mark.parametrize("field", ["org", "sub", "jti", "nbf", "iat", "iss", "aud", "exp"])
def test_missing_session_claim_rejected(field):
    data = claims()
    del data[field]
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(jwt.encode(data, settings.jwt_secret_key, algorithm="HS256"))


@pytest.mark.parametrize(("field", "value"), [("iss", "other"), ("aud", "other"), ("exp", 1)])
def test_invalid_session_claim_rejected(field, value):
    data = claims()
    data[field] = value
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(jwt.encode(data, settings.jwt_secret_key, algorithm="HS256"))


def test_session_signed_with_another_key_is_rejected():
    token = jwt.encode(claims(), "independent-test-key-not-the-service-key", algorithm="HS256")
    with pytest.raises(jwt.InvalidSignatureError):
        decode_access_token(token)


@pytest.mark.asyncio
async def test_permission_seed_preserves_existing_deactivation(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock
    from scripts.seeds import seed_permissions as seed

    stored = SimpleNamespace(code="CUSTOMER_VIEW", name="Retired label", status="INACTIVE")
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = stored
    session.execute.return_value = result
    factory = MagicMock()
    factory.return_value.__aenter__.return_value = session
    monkeypatch.setattr(seed, "AsyncSessionLocal", factory)
    monkeypatch.setattr(seed, "PERMISSIONS", [{
        "code": "CUSTOMER_VIEW", "name": "View customers", "description": "View", "module": "CUSTOMER",
    }])
    await seed.seed_permissions()
    assert stored.status == "INACTIVE"
    assert stored.name == "View customers"
    session.commit.assert_awaited_once()


def test_validation_does_not_return_submitted_password():
    with TestClient(app) as client:
        invalid = "sensitive" * 30
        response = client.post("/auth/login", json={"hostname": "test.invalid", "username": "example", "password": invalid})
        assert response.status_code == 422
        assert invalid not in response.text and "input" not in response.json()["detail"][0]


def test_registered_business_routes_declare_authentication_and_known_permissions():
    from scripts.diagnostics.check_route_policies import inventory
    report = inventory()
    assert report["operations"] > 0 and report["issues"] == []


@pytest.mark.asyncio
async def test_disabled_configured_workflow_cannot_be_used_by_a_permitted_operator(monkeypatch):
    from unittest.mock import AsyncMock
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.modules.configuration.services.workflow_availability import require_workflow_enabled, EffectiveAvailabilityService
    resolve = AsyncMock(return_value=SimpleNamespace(available=False))
    monkeypatch.setattr(EffectiveAvailabilityService, "resolve", resolve)
    tenant, branch = uuid4(), uuid4()
    with pytest.raises(HTTPException) as denied:
        await require_workflow_enabled(AsyncMock(), tenant, "PRODUCT_SELL", branch)
    assert denied.value.status_code == 403
    resolve.assert_awaited_once_with(organization_id=tenant, capability_key="RETAIL_PRODUCTS", branch_id=branch)
    await require_workflow_enabled(AsyncMock(), tenant, "BILLING_CREATE", branch)
    assert resolve.await_count == 1
