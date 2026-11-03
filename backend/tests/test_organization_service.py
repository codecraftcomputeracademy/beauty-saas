"""Standalone asyncio smoke tests for OrganizationService.

Run from any working directory with:
    python path/to/backend/tests/test_organization_service.py

Requires a running PostgreSQL database with the test organization seeded.
"""

import asyncio
import sys
from pathlib import Path

# Ensure the backend directory is importable even when this script is launched
# from the repository root or another working directory.
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import AsyncSessionLocal  # noqa: E402
import app.model_registry  # noqa: E402,F401
from app.modules.organization.services.organization_service import (  # noqa: E402
    OrganizationService,
)


async def main() -> None:
    async with AsyncSessionLocal() as session:
        service = OrganizationService(session)

        organization = await service.get_by_hostname("test-beauty.localhost")
        assert organization is not None, "Expected test organization to exist"
        assert organization.hostname == "test-beauty.localhost"
        print("PASS: service hostname lookup")

        organization_by_id = await service.get_by_id(organization.id)
        assert organization_by_id is not None, "Expected service ID lookup to succeed"
        assert organization_by_id.id == organization.id
        print("PASS: service ID lookup")

        unknown = await service.get_by_hostname("unknown-beauty.localhost")
        assert unknown is None, "Unknown hostname should return None"
        print("PASS: service unknown hostname")

    print("\nAll OrganizationService asyncio checks passed.")


if __name__ == "__main__":
    asyncio.run(main())
