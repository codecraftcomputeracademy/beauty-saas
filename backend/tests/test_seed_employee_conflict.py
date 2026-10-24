import asyncio
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

import app.model_registry  # noqa: F401

from app.database import AsyncSessionLocal

from app.modules.customer.models.customer import Customer
from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.catalog.models.service import Service
from app.modules.catalog.models.branch_service import BranchService

from app.modules.scheduling.models.appointment import (
    Appointment,
    AppointmentStatus,
)
from app.modules.scheduling.models.appointment_service import (
    AppointmentService,
)
from app.modules.scheduling.models.appointment_service_employee import (
    AppointmentServiceEmployee,
)


ORG_ID = UUID("5d3602f7-042b-4422-a030-5360569b68e5")
BRANCH_ID = UUID("9a8d84b8-56fa-434d-8546-73ea75b35a42")
EMPLOYEE_ID = UUID("452afac3-6df2-4dba-ab1a-e2927f8b37a6")


async def main():
    async with AsyncSessionLocal() as session:

        customer_id = uuid4()
        category_id = uuid4()
        service_id = uuid4()
        branch_service_id = uuid4()
        appointment_id = uuid4()
        appointment_service_id = uuid4()

        # ---------------------------------------------------------
        # Customer
        # ---------------------------------------------------------

        customer = Customer(
            id=customer_id,
            organization_id=ORG_ID,
            customer_code="TEST-CUST-001",
            first_name="Conflict",
            last_name="Test",
            display_name="Conflict Test",
            status="ACTIVE",
        )

        session.add(customer)
        await session.flush()
        # ---------------------------------------------------------
        # Service category
        # ---------------------------------------------------------

        category = ServiceCategory(
            id=category_id,
            organization_id=ORG_ID,
            code="TEST-HAIR",
            name="Test Hair Services",
            status="ACTIVE",
        )

        session.add(category)
        await session.flush()
        # ---------------------------------------------------------
        # Service
        # ---------------------------------------------------------

        service = Service(
            id=service_id,
            organization_id=ORG_ID,
            category_id=category_id,
            code="TEST-SVC-001",
            name="Test Haircut",
            description="Conflict testing service",
            duration_minutes=60,
            status="ACTIVE",
        )

        session.add(service)
        await session.flush()

        # ---------------------------------------------------------
        # Branch service
        # ---------------------------------------------------------

        branch_service = BranchService(
            id=branch_service_id,
            organization_id=ORG_ID,
            branch_id=BRANCH_ID,
            service_id=service_id,
            duration_minutes=60,
            price=Decimal("500.00"),
            status=True,
        )

        session.add(branch_service)
        await session.flush()
        # ---------------------------------------------------------
        # Appointment
        # ---------------------------------------------------------

        appointment = Appointment(
            id=appointment_id,
            organization_id=ORG_ID,
            branch_id=BRANCH_ID,
            customer_id=customer_id,
            appointment_number="TEST-APT-001",
            scheduled_start=datetime.fromisoformat(
                "2026-09-24T10:00:00+05:30"
            ),
            scheduled_end=datetime.fromisoformat(
                "2026-09-24T11:00:00+05:30"
            ),
            status=AppointmentStatus.BOOKED,
            notes="Employee conflict test",
        )

        session.add(appointment)
        await session.flush()
        # ---------------------------------------------------------
        # Appointment service
        # ---------------------------------------------------------

        appointment_service = AppointmentService(
            id=appointment_service_id,
            organization_id=ORG_ID,
            branch_id=BRANCH_ID,
            appointment_id=appointment_id,
            branch_service_id=branch_service_id,
            quantity=1,
            duration_minutes=60,
            unit_price=Decimal("500.00"),
            scheduled_start=datetime.fromisoformat(
                "2026-09-24T10:00:00+05:30"
            ),
            scheduled_end=datetime.fromisoformat(
                "2026-09-24T11:00:00+05:30"
            ),
        )

        session.add(appointment_service)
        await session.flush()
        # ---------------------------------------------------------
        # Employee allocation
        # ---------------------------------------------------------

        allocation = AppointmentServiceEmployee(
            id=uuid4(),
            organization_id=ORG_ID,
            branch_id=BRANCH_ID,
            appointment_service_id=appointment_service_id,
            employee_id=EMPLOYEE_ID,
        )

        session.add(allocation)

        await session.commit()

        print("Appointment conflict test data created.")
        print(f"Appointment ID: {appointment_id}")
        print(f"Appointment Service ID: {appointment_service_id}")
        print(f"Employee ID: {EMPLOYEE_ID}")


if __name__ == "__main__":
    asyncio.run(main())