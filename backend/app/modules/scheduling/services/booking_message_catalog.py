from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.modules.scheduling.services.booking_service import BookingValidationResult


BOOKING_MESSAGE_CATALOG = {
    "INVALID_TIME": "Choose an end time after the start time on the same branch-local date.",
    "INVALID_BRANCH_SERVICE": "This service is not active at the selected branch. Choose another service or branch.",
    "BRANCH_NOT_FOUND": "The selected branch is no longer available. Choose an active branch.",
    "BRANCH_TIMEZONE_INVALID": "This branch's time zone is not configured correctly. Contact an administrator.",
    "BRANCH_HOLIDAY": "The branch is closed for a holiday on this date. Choose another date.",
    "BRANCH_CLOSED": "The branch is closed on the selected day. Choose another date.",
    "OUTSIDE_OPERATING_HOURS": "The selected time is outside the branch's operating hours. Choose a time during open hours.",
    "EMPLOYEE_UNAVAILABLE": "The selected employee is not available at this time. Choose another employee or time.",
    "EMPLOYEE_CONFLICT": "The selected employee already has another service scheduled at this time.",
    "EMPLOYEE_STAFFING_INSUFFICIENT": "Assign the required number of eligible employees to this service.",
    "RESOURCE_UNAVAILABLE": "The selected room or resource is not available at this time.",
    "RESOURCE_CONFLICT": "The selected room or resource is already booked for this time.",
    "RESOURCE_REQUIREMENT_NOT_MET": "This service requires a room or resource. Select one to continue.",
    "VALIDATION_FAILED": "This booking could not be validated. Review the selected branch, service, time, staff, and resources.",
}


def booking_validation_message(result: BookingValidationResult) -> str:
    """Resolve internal validation results into operator-facing copy."""
    if result.reason is None:
        return BOOKING_MESSAGE_CATALOG["VALIDATION_FAILED"]

    key = result.detail_code or result.reason.value
    return BOOKING_MESSAGE_CATALOG.get(key, BOOKING_MESSAGE_CATALOG["VALIDATION_FAILED"])
