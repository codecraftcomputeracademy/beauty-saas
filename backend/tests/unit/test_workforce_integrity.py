from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
import pytest
from fastapi import HTTPException, Response
from sqlalchemy.dialects import postgresql
from app.modules.employee.services.workforce_integrity import validate_period, validate_manager, review_employee_write
from app.modules.employee.services.workforce_schedule import validate_schedules
from app.modules.employee.services.employee_service import employee_filters


@pytest.mark.parametrize("changes", [
    {"started_on": date(2026, 12, 1)},
    {"ended_on": date(2026, 9, 30)},
    {"ended_on": date(2026, 12, 1)},
    {"probation_end_date": date(2026, 9, 30)},
    {"confirmation_date": date(2026, 9, 30)},
])
def test_invalid_lifecycle_dates_rejected(changes):
    values = {"started_on": date(2026, 10, 1), "today": date(2026, 11, 27), **changes}
    with pytest.raises(ValueError):
        validate_period(**values)


def test_same_day_employment_and_future_probation_supported():
    validate_period(date(2026,11,27), date(2026,11,27), probation_end_date=date(2027,1,1), today=date(2026,11,27))


def shift(branch, start, end, day=0):
    return SimpleNamespace(branch_id=branch, day_of_week=day, starts_at=time(start), ends_at=time(end))


def test_adjacent_shifts_allowed_and_duplicate_shifts_rejected():
    validate_schedules([shift("A",9,12),shift("B",12,18)], {"A":"UTC","B":"UTC"},date(2026,11,27))
    with pytest.raises(HTTPException, match="overlap"):
        validate_schedules([shift("A",9,12),shift("B",11,18)], {"A":"UTC","B":"UTC"},date(2026,11,27))


def test_cross_zone_overlap_uses_instants():
    # Delhi 14:00 is 08:30 UTC.
    with pytest.raises(HTTPException, match="overlap"):
        validate_schedules([shift("A",9,12),shift("B",14,18)],
            {"A":"UTC","B":"Asia/Kolkata"},date(2026,11,27))


def test_next_dst_change_included_in_shift_review():
    # London 09:00 is 09:00 UTC in November but 08:00 UTC in summer.
    with pytest.raises(HTTPException, match="overlap"):
        validate_schedules([shift("A",8,9),shift("B",9,10)],
            {"A":"UTC","B":"Europe/London"},date(2026,11,27))


@pytest.mark.asyncio
async def test_manager_chain_rejects_cycle_without_writes():
    employee, manager = uuid4(), uuid4()
    db=AsyncMock()
    db.execute.side_effect=[MagicMock(scalar_one_or_none=lambda: SimpleNamespace(id=manager)),
                            MagicMock(scalar_one_or_none=lambda: employee)]
    with pytest.raises(ValueError, match="cycle"):
        await validate_manager(db, uuid4(), employee, manager)
    db.commit.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("review,status", [(None,428),("bad",422),("2026-11-26T00:00:00Z",409),("2026-11-27T00:00:00",409)])
async def test_review_denials_do_not_write_audit_or_employee(review,status):
    db=AsyncMock()
    db.add=MagicMock()
    stamp=datetime(2026,11,27,tzinfo=timezone.utc)
    employee=SimpleNamespace(updated_at=stamp)
    db.execute.return_value=MagicMock(scalar_one_or_none=lambda:employee)
    current=SimpleNamespace(organization_id=uuid4(),user_id=uuid4())
    with pytest.raises(HTTPException) as caught:
        await review_employee_write(uuid4(),None,Response(),review,current,db)
    assert caught.value.status_code==status
    assert employee.updated_at==stamp
    db.add.assert_not_called()


def test_employee_search_is_literal_and_scoped():
    from sqlalchemy import select
    from app.modules.employee.models.employee import Employee
    query=select(Employee.id).where(*employee_filters(uuid4(),"50%_","ACTIVE"))
    sql=str(query.compile(dialect=postgresql.dialect(),compile_kwargs={"literal_binds":True}))
    assert "50!%%!_" in sql and "ESCAPE '!'" in sql and "employees.organization_id =" in sql


def test_private_documents_have_distinct_route_permissions():
    from app.modules.employee.api.management import router
    from app.core.dependencies import require_permission
    # Permission dependency metadata comes from the registered closure.
    routes=[r for r in router.routes if "/documents" in r.path]
    assert len(routes)==4
    for route in routes:
        dependency=route.dependant.dependencies[0].call
        cells=[cell.cell_contents for cell in (dependency.__closure__ or ())]
        expected="EMPLOYEE_DOCUMENT_VIEW" if "GET" in route.methods else "EMPLOYEE_DOCUMENT_MANAGE"
        assert expected in cells


@pytest.mark.parametrize("section,body,expected", [
    ("branches", {"ids": ["a"], "password": "secret"}, {"ids": ["a"]}),
    ("schedules", [{"branch_id": "a", "day_of_week": 1, "temporary_password": "secret"}],
        [{"branch_id": "a", "day_of_week": 1}]),
    ("schedule-exceptions", {"branch_id": "a", "reason": "private detail", "exception_type": "OFF"},
        {"branch_id": "a", "exception_type": "OFF"}),
])
def test_workforce_audit_ignores_unrecognized_and_private_request_fields(section, body, expected):
    from app.modules.employee.services.workforce_integrity import reviewed_setup_change
    assert reviewed_setup_change(section, body) == expected
