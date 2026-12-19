import asyncio
import logging
import re

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.core import health
from app.core.config import settings
from app.core.request_context import RequestContextMiddleware
from main import app


def test_existing_health_contract_and_auth_denial_are_preserved():
    with TestClient(app) as client:
        live = client.get("/health")
        denied = client.get("/employees")
    assert live.status_code == 200
    assert live.json() == {"status": "ok"}
    assert denied.status_code == 401
    assert re.fullmatch(r"[a-f0-9]{32}", live.headers["X-Request-ID"])
    assert denied.headers["X-Request-ID"] != live.headers["X-Request-ID"]


def test_readiness_reports_success_without_disclosing_configuration(monkeypatch):
    async def available():
        return None
    monkeypatch.setattr(health, "check_database_ready", available)
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok", "schema": "ok"}}
    assert response.headers["Cache-Control"] == "no-store"


def test_readiness_failure_is_sanitized_and_does_not_break_liveness(monkeypatch, caplog):
    async def unavailable():
        raise RuntimeError("postgresql://secret-password@private-host/customer-data")
    monkeypatch.setattr(health, "check_database_ready", unavailable)
    with caplog.at_level(logging.INFO), TestClient(app) as client:
        response = client.get("/health/ready")
        assert client.get("/health").status_code == 200
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "checks": {"database": "unavailable"}}
    assert "secret-password" not in response.text + caplog.text


def test_readiness_timeout_cancels_the_probe(monkeypatch):
    cancelled = []
    async def hung():
        try:
            await asyncio.sleep(10)
        finally:
            cancelled.append(True)
    monkeypatch.setattr(health, "check_database_ready", hung)
    monkeypatch.setattr(settings, "readiness_timeout_seconds", 0.01)
    with TestClient(app) as client:
        assert client.get("/health/ready").status_code == 503
    assert cancelled == [True]


def test_error_and_denial_logs_are_correlated_without_sensitive_values(caplog):
    isolated = FastAPI()
    isolated.add_middleware(RequestContextMiddleware)

    @isolated.get("/failure/{customer_id}")
    async def fail(customer_id: str):
        raise ValueError("private-password-123")

    @isolated.get("/denied")
    async def deny():
        raise HTTPException(403, "Permission denied")

    with caplog.at_level(logging.INFO, logger="beauty.requests"), TestClient(isolated) as client:
        failure = client.get("/failure/private-customer?token=private-token", headers={"X-Request-ID": "untrusted-id", "Authorization": "Bearer private-bearer"})
        denial = client.get("/denied")
    assert failure.status_code == 500
    assert failure.json() == {"detail": "Internal server error"}
    assert denial.status_code == 403
    assert denial.json() == {"detail": "Permission denied"}
    request_id = failure.headers["X-Request-ID"]
    assert request_id != "untrusted-id"
    assert any(getattr(record, "request_id", None) == request_id for record in caplog.records)
    own_logs = " ".join(r.getMessage() for r in caplog.records if r.name == "beauty.requests")
    assert any(getattr(record, "route_template", None) == "/failure/{customer_id}" for record in caplog.records)
    for private in ("private-password", "private-customer", "private-token", "private-bearer"):
        assert private not in own_logs + failure.text


def test_cors_allows_configured_frontend_and_exposes_request_id():
    with TestClient(app) as client:
        response = client.get("/health", headers={"Origin": "http://localhost:5173"})
        other = client.get("/health", headers={"Origin": "https://untrusted.example"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "X-Request-ID" in response.headers["access-control-expose-headers"]
    assert "access-control-allow-origin" not in other.headers


def test_application_openapi_keeps_business_routes_and_unique_operation_ids():
    schema = app.openapi()
    assert {"/auth/login", "/employees", "/appointments", "/health", "/health/ready"}.issubset(schema["paths"])
    operations = [operation["operationId"] for path in schema["paths"].values() for operation in path.values() if isinstance(operation, dict) and "operationId" in operation]
    assert len(operations) == len(set(operations))
