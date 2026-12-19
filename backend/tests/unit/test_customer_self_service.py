from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace as Row
from uuid import uuid4
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from app.modules.customer.portal.booking import local_instants, change_allowed, check_slot, visit_revision
from app.modules.customer.portal.appointments import BookingIn, CancelIn
from app.modules.customer.portal.finances import invoice_document
from app.modules.scheduling.services.appointment_policy import DEFAULT_SETTINGS


def test_local_time_does_not_invent_a_spring_gap():
    assert local_instants(datetime(2027, 3, 14, 2, 30), "America/New_York") == []


def test_fall_overlap_returns_both_distinct_instants():
    values = local_instants(datetime(2027, 11, 7, 1, 30), "America/New_York")
    assert len(values) == 2 and values[1] - values[0] == timedelta(hours=1)


def test_india_local_time_is_not_browser_timezone():
    assert local_instants(datetime(2027, 1, 2, 10), "Asia/Kolkata") == [datetime(2027, 1, 2, 4, 30, tzinfo=timezone.utc)]


def test_slot_grid_uses_branch_wall_clock():
    now = datetime(2027, 1, 1, tzinfo=timezone.utc)
    policy = {**DEFAULT_SETTINGS, "slot_interval_minutes": 60}
    branch = Row(timezone="Asia/Kolkata")
    check_slot(datetime(2027, 1, 2, 4, 30, tzinfo=timezone.utc), branch, policy, now)
    with pytest.raises(HTTPException):
        check_slot(datetime(2027, 1, 2, 4, tzinfo=timezone.utc), branch, policy, now)


@pytest.mark.parametrize("action", ["cancel", "reschedule"])
def test_cutoff_is_inclusive_but_started_visits_cannot_change(action):
    now = datetime(2027, 1, 1, tzinfo=timezone.utc)
    visit = Row(status="CONFIRMED", booking_source="ONLINE", scheduled_start=now + timedelta(minutes=120))
    lines = [(Row(status="PENDING"), [], [])]
    change_allowed(visit, lines, DEFAULT_SETTINGS, action, now)
    with pytest.raises(HTTPException): change_allowed(visit, lines, DEFAULT_SETTINGS, action, now + timedelta(microseconds=1))
    lines[0][0].status = "IN_PROGRESS"
    with pytest.raises(HTTPException): change_allowed(visit, lines, DEFAULT_SETTINGS, action, now)


@pytest.mark.parametrize("status", ["DRAFT", "CHECKED_IN", "IN_PROGRESS", "COMPLETED", "CANCELLED", "NO_SHOW"])
def test_only_unarrived_appointments_can_be_changed(status):
    visit = Row(status=status, booking_source="ONLINE", scheduled_start=datetime.now(timezone.utc)+timedelta(days=2))
    with pytest.raises(HTTPException): change_allowed(visit, [(Row(status="PENDING"), [], [])], DEFAULT_SETTINGS, "cancel")


def test_policy_disabling_new_sales_does_not_prevent_cancellation():
    visit = Row(status="CONFIRMED", booking_source="ONLINE", scheduled_start=datetime.now(timezone.utc)+timedelta(days=2))
    assert DEFAULT_SETTINGS["customer_booking_enabled"] is False
    change_allowed(visit, [(Row(status="PENDING"), [], [])], DEFAULT_SETTINGS, "cancel")
    with pytest.raises(HTTPException):
        change_allowed(visit, [(Row(status="PENDING"), [], [])], {**DEFAULT_SETTINGS, "customer_cancel_enabled": False}, "cancel")


def test_review_detects_assignment_and_price_changes_without_header_update():
    start = datetime(2027, 1, 1, tzinfo=timezone.utc)
    visit = Row(id=uuid4(), customer_id=uuid4(), branch_id=uuid4(), status="BOOKED", scheduled_start=start, scheduled_end=start+timedelta(minutes=30))
    line = Row(id=uuid4(), branch_service_id=uuid4(), status="PENDING", quantity=1, duration_minutes=30, unit_price=Decimal("100"), scheduled_start=start, scheduled_end=visit.scheduled_end)
    initial = visit_revision(visit, [(line, [], [])])
    assert initial != visit_revision(visit, [(line, [uuid4()], [])])
    line.unit_price = Decimal("101")
    assert initial != visit_revision(visit, [(line, [], [])])


def test_customer_cannot_supply_price_staff_customer_or_admin_status():
    body = dict(operation_key=uuid4(), branch_id=uuid4(), service_ids=[uuid4()], scheduled_start="2027-01-01T10:00:00Z", quote_review="a"*64)
    for key, value in {"customer_id": str(uuid4()), "status": "COMPLETED", "unit_price": "0", "employee_ids": []}.items():
        with pytest.raises(ValidationError): BookingIn(**body, **{key: value})
    with pytest.raises(ValidationError): BookingIn(**{**body, "scheduled_start": "2027-01-01T10:00:00"})
    with pytest.raises(ValidationError): CancelIn(operation_key=uuid4(), expected_revision="a"*64, reason=" ")


def test_receipt_projection_preserves_original_snapshot_and_nets_corrections():
    fields = {name: Decimal("0") for name in ("subtotal", "prepaid_amount", "discount_amount", "tax_amount", "balance_carried_amount", "transferred_amount", "total_amount", "credited_amount", "paid_amount")}
    fields.update(total_amount=Decimal("100"), paid_amount=Decimal("20"), credited_amount=Decimal("10"), transferred_amount=Decimal("30"))
    row = Row(id=uuid4(), invoice_number="OLD", customer_name_snapshot="Original name", created_at=datetime.now(timezone.utc), currency_code="INR", status="PARTIALLY_PAID", notes="PRIVATE", created_by_user_id=uuid4(), **fields)
    result = invoice_document(row, Row(name="Branch", timezone="UTC"))
    assert result["balance_due"] == "40" and result["total_amount"] == "100"
    assert result["customer_name"] == "Original name"
    assert "notes" not in result and "created_by_user_id" not in result
