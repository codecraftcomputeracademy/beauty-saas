"""Shared branch appointment policy resolution for staff and customer journeys."""
from datetime import timedelta, timezone
from fastapi import HTTPException
from sqlalchemy import select, text
import hashlib
from app.modules.organization.models.branch import Branch
from app.modules.scheduling.models.appointment_settings import AppointmentSettings

DEFAULT_SETTINGS = {
    "confirmation_mode": "AUTO_CONFIRM",
    "employee_assignment_required_at_booking": False,
    "employee_assignment_required_before_start": True,
    "new_customer_mode": "CREATE_PROFILE",
    "reminders_enabled": False,
    "branch_overrides_allowed": True,
    "walk_ins_enabled": True,
    "walkin_queue_order": "FIFO",
    "allow_walkin_conversion": True,
    "slot_interval_minutes": 15,
    "minimum_advance_minutes": 0,
    "maximum_advance_days": 90,
    "cancellation_cutoff_minutes": 120,
    "reschedule_cutoff_minutes": 120,
    "require_skip_reason": True,
    "auto_close_when_services_resolved": False,
    "customer_booking_enabled": False,
    "customer_reschedule_enabled": True,
    "customer_cancel_enabled": True,
}
ALLOWED_SETTINGS = set(DEFAULT_SETTINGS)

async def lock_policy(session, organization_id, *, write=False):
    # Shared transaction locks allow bookings in parallel; publication is exclusive.
    # Covers missing ORG/branch rows too, unlike a row lock on existing settings.
    key = int.from_bytes(hashlib.sha256(f"appointment-policy:{organization_id}".encode()).digest()[:8], "big", signed=True)
    name = "pg_advisory_xact_lock" if write else "pg_advisory_xact_lock_shared"
    await session.execute(text(f"SELECT {name}(:key)"), {"key": key})

def resolve_settings(organization_values=None, branch_values=None, *, branch_scope=False):
    organization = {**DEFAULT_SETTINGS, **(organization_values or {})}
    branch = dict(branch_values or {}) if branch_scope else {}
    allowed = bool(organization["branch_overrides_allowed"])
    effective = {**organization, **(branch if allowed else {})}
    return {
        "organization_settings": organization,
        "branch_settings": branch,
        "effective_settings": effective,
        "scope": "BRANCH" if branch_scope else "ORGANIZATION",
        "branch_overrides_allowed": allowed,
    }

async def settings_document(session, organization_id, branch_id=None, *, require_active_branch=True):
    if branch_id and require_active_branch:
        branch = await session.scalar(select(Branch.id).where(
            Branch.id == branch_id, Branch.organization_id == organization_id, Branch.status == "ACTIVE"))
        if branch is None:
            raise HTTPException(404, "Active branch not found")
    scopes = ["ORG"] + ([f"BRANCH:{branch_id}"] if branch_id else [])
    rows = (await session.scalars(select(AppointmentSettings).where(
        AppointmentSettings.organization_id == organization_id, AppointmentSettings.scope_key.in_(scopes)))).all()
    values = {row.scope_key: row.settings for row in rows}
    return resolve_settings(values.get("ORG"), values.get(f"BRANCH:{branch_id}"), branch_scope=bool(branch_id))

async def effective_settings(session, organization_id, branch_id):
    return (await settings_document(session, organization_id, branch_id, require_active_branch=False))["effective_settings"]

def validate_booking_window(scheduled_start, now, values):
    if scheduled_start.tzinfo is None or scheduled_start.utcoffset() is None:
        raise HTTPException(422, "scheduled_start must include a timezone offset")
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Booking clock must be timezone-aware")
    start = scheduled_start.astimezone(timezone.utc)
    instant = now.astimezone(timezone.utc)
    if start < instant + timedelta(minutes=int(values.get("minimum_advance_minutes", 0))):
        raise HTTPException(422, "Appointment does not meet the minimum advance-notice policy")
    if start > instant + timedelta(days=int(values.get("maximum_advance_days", 90))):
        raise HTTPException(422, "Appointment exceeds the maximum advance-booking window")
