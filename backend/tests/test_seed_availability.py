from app.models.base import Base
import app.model_registry  # noqa: F401

from datetime import date, time

import asyncio
from datetime import date, time
from uuid import uuid4

from sqlalchemy import select

from app.database import AsyncSessionLocal
from app.modules.organization.models.organization import Organization
from app.modules.organization.models.branch import Branch
from app.modules.scheduling.models.branch_business_hours import (
    BranchBusinessHours,
)


async def main():
    async with AsyncSessionLocal() as session:

        # ---------------------------------------------------------
        # Organization
        # ---------------------------------------------------------

        organization = Organization(
            id=uuid4(),
            client_id=f"TEST-{uuid4().hex[:8].upper()}",
            name="Test Beauty Salon",
            slug=f"test-beauty-{uuid4().hex[:8]}",
            code=f"TEST-{uuid4().hex[:8].upper()}",
            validity_until=date(2099, 12, 31),
        )
        
        session.add(organization)
        await session.flush()

        # ---------------------------------------------------------
        # Branch
        # ---------------------------------------------------------

        branch = Branch(
            id=uuid4(),
            organization_id=organization.id,
            code="MAIN",
            name="Main Branch",
            display_name="Main Branch",
        )

        session.add(branch)
        await session.flush()

        # ---------------------------------------------------------
        # Monday-Friday: 09:00-13:00 and 14:00-20:00
        # ---------------------------------------------------------

        for day in range(5):

            session.add(
                BranchBusinessHours(
                    id=uuid4(),
                    organization_id=organization.id,
                    branch_id=branch.id,
                    day_of_week=day,
                    is_closed=False,
                    opens_at=time(9, 0),
                    closes_at=time(13, 0),
                )
            )

            session.add(
                BranchBusinessHours(
                    id=uuid4(),
                    organization_id=organization.id,
                    branch_id=branch.id,
                    day_of_week=day,
                    is_closed=False,
                    opens_at=time(14, 0),
                    closes_at=time(20, 0),
                )
            )

        # ---------------------------------------------------------
        # Saturday closed
        # ---------------------------------------------------------

        session.add(
            BranchBusinessHours(
                id=uuid4(),
                organization_id=organization.id,
                branch_id=branch.id,
                day_of_week=5,
                is_closed=True,
                opens_at=None,
                closes_at=None,
            )
        )

        # ---------------------------------------------------------
        # Sunday closed
        # ---------------------------------------------------------

        session.add(
            BranchBusinessHours(
                id=uuid4(),
                organization_id=organization.id,
                branch_id=branch.id,
                day_of_week=6,
                is_closed=True,
                opens_at=None,
                closes_at=None,
            )
        )

        await session.commit()

        print()
        print("TEST DATA CREATED")
        print("-----------------")
        print("Organization ID:", organization.id)
        print("Branch ID:      ", branch.id)
        print()


if __name__ == "__main__":
    asyncio.run(main())