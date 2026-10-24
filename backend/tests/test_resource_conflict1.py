import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID

import app.model_registry  # noqa: F401

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.modules.scheduling.models.appointment import (
    Appointment,
    AppointmentStatus,
)
from app.modules.scheduling.models.appointment_service_resource import (
    AppointmentServiceResource,
)
from app.modules.scheduling.services.resource_conflict_service import (
    ResourceConflictService,
)


ORG_ID = UUID(
    "5d3602f7-042b-4422-a030-5360569b68e5"
)

BRANCH_ID = UUID(
    "9a8d84b8-56fa-434d-8546-73ea75b35a42"
)

APPOINTMENT_ID = UUID(
    "53aac011-58e9-4240-8b07-f3f9ad4a79f0"
)

APPOINTMENT_SERVICE_ID = UUID(
    "77d2710d-f0bc-4d53-83bf-ec8e8ea24ff7"
)

RESOURCE_ID = UUID(
    "8b249905-312f-4629-97b3-ec8e8ea24ff7"
)

IST = timezone(timedelta(hours=5, minutes=30))


def dt(value: str) -> datetime:
    """Convert an ISO datetime string to timezone-aware IST."""
    return datetime.fromisoformat(value).replace(tzinfo=IST)


async def run_test(
    service: ResourceConflictService,
    name: str,
    start: datetime,
    end: datetime,
    expected: bool,
):
    actual = await service.has_conflict(
        organization_id=ORG_ID,
        resource_id=RESOURCE_ID,
        branch_id=BRANCH_ID,
        requested_start=start,
        requested_end=end,
    )

    result = "PASS" if actual == expected else "FAIL"

    print(
        f"{result} | {name} | "
        f"Expected={expected}, Actual={actual}"
    )


async def main():
    async with AsyncSessionLocal() as session:

        # ---------------------------------------------------------
        # 1. Ensure the appointment-service/resource allocation exists
        # ---------------------------------------------------------

        result = await session.execute(
            select(AppointmentServiceResource).where(
                AppointmentServiceResource.organization_id
                == ORG_ID,
                AppointmentServiceResource.branch_id
                == BRANCH_ID,
                AppointmentServiceResource.appointment_service_id
                == APPOINTMENT_SERVICE_ID,
                AppointmentServiceResource.resource_id
                == RESOURCE_ID,
            )
        )

        allocation = result.scalar_one_or_none()

        if allocation is None:
            allocation = AppointmentServiceResource(
                organization_id=ORG_ID,
                branch_id=BRANCH_ID,
                appointment_service_id=APPOINTMENT_SERVICE_ID,
                resource_id=RESOURCE_ID,
            )

            session.add(allocation)
            await session.flush()

            print("Resource allocation created.")
            print(f"Allocation ID: {allocation.id}")

        else:
            print("Resource allocation already exists.")
            print(f"Allocation ID: {allocation.id}")

        # ---------------------------------------------------------
        # 2. Verify the appointment exists
        # ---------------------------------------------------------

        appointment = await session.get(
            Appointment,
            APPOINTMENT_ID,
        )

        if appointment is None:
            raise RuntimeError(
                "Existing test appointment was not found."
            )

        print(f"Appointment ID: {appointment.id}")
        print(f"Current status: {appointment.status.value}")

        # ---------------------------------------------------------
        # 3. Create conflict service
        # ---------------------------------------------------------

        service = ResourceConflictService(session)

        print()
        print("RESOURCE CONFLICT TESTS")
        print("-----------------------")

        # Existing appointment:
        #
        # 10:00–11:00 IST
        #
        # Stored in PostgreSQL as:
        #
        # 04:30–05:30 UTC

        # ---------------------------------------------------------
        # Test 1: Before existing appointment
        # ---------------------------------------------------------

        await run_test(
            service,
            "Before existing appointment",
            dt("2026-09-24T08:00:00"),
            dt("2026-09-24T09:00:00"),
            False,
        )

        # ---------------------------------------------------------
        # Test 2: After existing appointment
        # ---------------------------------------------------------

        await run_test(
            service,
            "After existing appointment",
            dt("2026-09-24T11:00:00"),
            dt("2026-09-24T12:00:00"),
            False,
        )

        # ---------------------------------------------------------
        # Test 3: Exact same time
        # ---------------------------------------------------------

        await run_test(
            service,
            "Exact same time",
            dt("2026-09-24T10:00:00"),
            dt("2026-09-24T11:00:00"),
            True,
        )

        # ---------------------------------------------------------
        # Test 4: Overlaps existing appointment start
        # ---------------------------------------------------------

        await run_test(
            service,
            "Overlaps existing start",
            dt("2026-09-24T09:30:00"),
            dt("2026-09-24T10:30:00"),
            True,
        )

        # ---------------------------------------------------------
        # Test 5: Overlaps existing appointment end
        # ---------------------------------------------------------

        await run_test(
            service,
            "Overlaps existing end",
            dt("2026-09-24T10:30:00"),
            dt("2026-09-24T11:30:00"),
            True,
        )

        # ---------------------------------------------------------
        # Test 6: Existing appointment inside requested window
        # ---------------------------------------------------------

        await run_test(
            service,
            "Existing appointment inside requested window",
            dt("2026-09-24T09:00:00"),
            dt("2026-09-24T12:00:00"),
            True,
        )

        # ---------------------------------------------------------
        # Test 7: Exact back-to-back
        # ---------------------------------------------------------

        await run_test(
            service,
            "Exact back-to-back",
            dt("2026-09-24T11:00:00"),
            dt("2026-09-24T12:00:00"),
            False,
        )

        # ---------------------------------------------------------
        # Test 8: Exclude current appointment service
        # ---------------------------------------------------------

        actual = await service.has_conflict(
            organization_id=ORG_ID,
            resource_id=RESOURCE_ID,
            branch_id=BRANCH_ID,
            requested_start=dt("2026-09-24T10:00:00"),
            requested_end=dt("2026-09-24T11:00:00"),
            exclude_appointment_service_id=APPOINTMENT_SERVICE_ID,
        )

        result = "PASS" if actual is False else "FAIL"

        print(
            f"{result} | Exclude current appointment | "
            f"Expected=False, Actual={actual}"
        )

        # ---------------------------------------------------------
        # Tests 9–12: Appointment status behavior
        #
        # Only BOOKED, CONFIRMED and IN_PROGRESS should consume
        # resource capacity.
        # ---------------------------------------------------------

        statuses = [
            (
                AppointmentStatus.DRAFT,
                "DRAFT",
            ),
            (
                AppointmentStatus.COMPLETED,
                "COMPLETED",
            ),
            (
                AppointmentStatus.CANCELLED,
                "CANCELLED",
            ),
            (
                AppointmentStatus.NO_SHOW,
                "NO_SHOW",
            ),
        ]

        for status, name in statuses:

            appointment.status = status

            await session.flush()

            await run_test(
                service,
                f"{name} appointment",
                dt("2026-09-24T10:00:00"),
                dt("2026-09-24T11:00:00"),
                False,
            )

        # ---------------------------------------------------------
        # Restore original appointment status
        # ---------------------------------------------------------

        appointment.status = AppointmentStatus.BOOKED

        await session.commit()

        print()
        print("Appointment status restored to BOOKED.")
        print("Resource conflict tests completed.")


if __name__ == "__main__":
    asyncio.run(main())