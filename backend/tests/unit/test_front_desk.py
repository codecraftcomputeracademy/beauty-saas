from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from pydantic import ValidationError
import pytest
from sqlalchemy.dialects import postgresql

from app.modules.scheduling.api.appointments import AppointmentCreate, AppointmentServiceInput
from app.modules.scheduling.services.employee_conflict_service import EmployeeConflictService
from app.modules.scheduling.services.resource_conflict_service import ResourceConflictService


@pytest.mark.parametrize("field", ["employee_ids", "resource_ids"])
@pytest.mark.parametrize("legacy", [True, False])
def test_duplicate_allocation_rejected_before_writing(field, legacy):
    duplicate = uuid4()
    line = {"branch_service_id": uuid4(), field: [duplicate, duplicate]}
    body = line if legacy else {"services": [line]}
    with pytest.raises(ValidationError, match="once per service"):
        AppointmentCreate(branch_id=uuid4(), customer_id=uuid4(), scheduled_start=datetime.now(timezone.utc), **body)


def test_single_service_legacy_request_keeps_distinct_team():
    team = [uuid4(), uuid4()]
    line = AppointmentServiceInput(branch_service_id=uuid4(), employee_ids=team)
    request = AppointmentCreate(branch_id=uuid4(), customer_id=uuid4(), scheduled_start=datetime.now(timezone.utc),
                                **line.model_dump())
    assert request.normalized_services() == [line]


@pytest.mark.asyncio
@pytest.mark.parametrize("service, branch_filter", [(EmployeeConflictService, False), (ResourceConflictService, True)])
async def test_reservation_query_boundaries_and_scope(service, branch_filter):
    session = AsyncMock()
    result = MagicMock()
    result.scalar_one_or_none.return_value = None
    session.execute.return_value = result
    start = datetime.now(timezone.utc)
    await service(session).has_conflict(uuid4(), uuid4(), uuid4(), start, start + timedelta(minutes=15))
    stmt = session.execute.await_args.args[0]
    sql = str(stmt.compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    assert "CHECKED_IN" in sql and "PENDING" in sql and "SKIPPED" not in sql
    assert "scheduled_start < " in sql and "scheduled_end > " in sql
    assert ("appointments.branch_id =" in sql) == branch_filter
    assert "appointments.organization_id =" in sql


@pytest.mark.asyncio
@pytest.mark.parametrize("state,retryable", [("40P01", True), ("40001", True), ("23503", False)])
async def test_scheduling_db_conflicts_keep_draft_retry_safe(state, retryable):
    from fastapi import HTTPException
    from sqlalchemy.exc import DBAPIError
    from app.modules.scheduling.api.appointment_permissions import scheduling_write_session

    session = AsyncMock()
    dependency = scheduling_write_session(session)
    assert await anext(dependency) is session
    cause = Exception()
    cause.sqlstate = state
    error = DBAPIError(None, None, cause)
    with pytest.raises(HTTPException if retryable else DBAPIError) as caught:
        await dependency.athrow(error)
    if retryable:
        assert caught.value.status_code == 409
        session.rollback.assert_awaited_once()
    else:
        assert caught.value is error
