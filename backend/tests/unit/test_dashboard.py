from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from app.modules.analytics.api import dashboard
from app.modules.billing.services.business_day import day_bounds
from app.core.auth_context import CurrentUserContext


def test_visit_counts_are_disjoint_and_ignore_non_attendance_states():
    counts = dashboard.visit_counts([
        ("BOOKED", "APPOINTMENT", 501), ("IN_PROGRESS", "WALK_IN", 2),
        ("CHECKED_IN", "APPOINTMENT", 3), ("COMPLETED", "WALK_IN", 4),
        ("CANCELLED", "WALK_IN", 20), ("NO_SHOW", "APPOINTMENT", 10), ("DRAFT", "APPOINTMENT", 6)])
    assert counts["visits"] == 510
    assert counts["walk_ins"] == 6
    assert counts["in_progress"] == 2
    assert counts["cancelled"] == 20 and counts["no_show"] == 10


@pytest.mark.parametrize(("day", "hours"), [(date(2026,3,8),23), (date(2026,11,1),25)])
def test_dashboard_day_bounds_follow_branch_dst(day, hours):
    start, end = day_bounds(SimpleNamespace(timezone="America/New_York"), day)
    assert (end-start).total_seconds() == hours*3600


@pytest.mark.asyncio
@pytest.mark.parametrize(("endpoint", "permission"), [
    (dashboard.dashboard_operations, "APPOINTMENT_VIEW"), (dashboard.dashboard_finance, "BILLING_VIEW")])
async def test_denied_snapshot_does_not_read_data(monkeypatch, endpoint, permission):
    guard = AsyncMock(side_effect=HTTPException(403, "Denied"))
    monkeypatch.setattr(dashboard, "ensure_branch_permission", guard)
    session = AsyncMock()
    current = CurrentUserContext(uuid4(), uuid4())
    branch = uuid4()
    with pytest.raises(HTTPException) as error:
        await endpoint(branch, date(2026,11,23), current, session)
    assert error.value.status_code == 403
    guard.assert_awaited_once_with(session, current, permission, branch)
    session.execute.assert_not_awaited()
    session.scalar.assert_not_awaited()
