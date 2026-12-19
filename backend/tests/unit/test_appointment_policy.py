from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from fastapi import HTTPException
from sqlalchemy.dialects import postgresql

from app.modules.scheduling.services.appointment_policy import (
    DEFAULT_SETTINGS, effective_settings, resolve_settings, settings_document, validate_booking_window,
)


def test_revoked_branch_override_cannot_reenable_itself():
    result = resolve_settings(
        {"branch_overrides_allowed": False, "minimum_advance_minutes": 90},
        {"branch_overrides_allowed": True, "minimum_advance_minutes": 0}, branch_scope=True)
    assert result["effective_settings"]["minimum_advance_minutes"] == 90
    assert result["effective_settings"]["branch_overrides_allowed"] is False
    assert result["branch_settings"]["minimum_advance_minutes"] == 0


def test_policy_reads_preserve_defaults_and_do_not_mutate_inputs():
    organization = {"minimum_advance_minutes": 60}
    branch = {"minimum_advance_minutes": 30}
    result = resolve_settings(organization, branch, branch_scope=True)
    assert result["effective_settings"]["minimum_advance_minutes"] == 30
    assert result["organization_settings"]["minimum_advance_minutes"] == 60
    assert result["effective_settings"]["require_skip_reason"] is True
    result["effective_settings"]["slot_interval_minutes"] = 999
    assert DEFAULT_SETTINGS["slot_interval_minutes"] == 15
    assert organization == {"minimum_advance_minutes": 60}
    assert branch == {"minimum_advance_minutes": 30}


@pytest.mark.parametrize("delta, allowed", [
    (timedelta(minutes=29, seconds=59), False),
    (timedelta(minutes=30), True),
    (timedelta(days=2), True),
    (timedelta(days=2, microseconds=1), False),
])
def test_booking_window_boundaries_are_inclusive_in_absolute_time(delta, allowed):
    now = datetime(2026, 11, 1, 0, 30, tzinfo=ZoneInfo("America/New_York"))
    start = (now.astimezone(timezone.utc) + delta).astimezone(ZoneInfo("Asia/Kolkata"))
    values = {"minimum_advance_minutes": 30, "maximum_advance_days": 2}
    if allowed:
        validate_booking_window(start, now, values)
    else:
        with pytest.raises(HTTPException) as error:
            validate_booking_window(start, now, values)
        assert error.value.status_code == 422


def test_ambiguous_naive_booking_timestamp_is_rejected():
    with pytest.raises(HTTPException, match="timezone offset"):
        validate_booking_window(datetime(2026, 12, 8), datetime.now(timezone.utc), {})


@pytest.mark.asyncio
async def test_policy_lookup_is_limited_to_tenant_and_selected_scopes():
    session = AsyncMock()
    org, branch = uuid4(), uuid4()
    result = MagicMock()
    result.all.return_value = [
        SimpleNamespace(scope_key="ORG", settings={"minimum_advance_minutes": 90}),
        SimpleNamespace(scope_key=f"BRANCH:{branch}", settings={"minimum_advance_minutes": 45}),
    ]
    session.scalars.return_value = result
    values = await effective_settings(session, org, branch)
    assert values["minimum_advance_minutes"] == 45
    stmt = session.scalars.await_args.args[0]
    sql = str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    assert str(org) in sql and str(branch) in sql and "'ORG'" in sql
    assert "appointment_settings.organization_id =" in sql


@pytest.mark.asyncio
async def test_public_settings_document_requires_an_active_own_branch():
    session = AsyncMock()
    session.scalar.return_value = None
    with pytest.raises(HTTPException) as error:
        await settings_document(session, uuid4(), uuid4())
    assert error.value.status_code == 404
    session.scalars.assert_not_awaited()
