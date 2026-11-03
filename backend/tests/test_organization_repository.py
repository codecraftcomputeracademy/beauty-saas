"""Standalone asyncio smoke tests for OrganizationRepository.

Run from any working directory with:
    python path/to/backend/tests/test_organization_repository.py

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
from app.modules.organization.repositories.organization_repository import (  # noqa: E402
    OrganizationRepository,
)


async def main() -> None:
    async with AsyncSessionLocal() as session:
        repository = OrganizationRepository(session)

        # 1. Exact hostname lookup
        organization = await repository.get_by_hostname("test-beauty.localhost")
        assert organization is not None, "Expected test organization to exist"
        assert organization.hostname == "test-beauty.localhost"
        print("PASS: hostname lookup")

        # 2. Normalization: uppercase + whitespace
        normalized = await repository.get_by_hostname("  TEST-BEAUTY.LOCALHOST  ")
        assert normalized is not None, "Expected normalized hostname lookup to succeed"
        assert normalized.id == organization.id
        assert normalized.hostname == "test-beauty.localhost"
        print("PASS: hostname normalization")

        # 3. Unknown hostname
        unknown = await repository.get_by_hostname("unknown-beauty.localhost")
        assert unknown is None, "Unknown hostname should return None"
        print("PASS: unknown hostname")

        # 4. Lookup by ID
        organization_by_id = await repository.get_by_id(organization.id)
        assert organization_by_id is not None, "Expected organization ID lookup to succeed"
        assert organization_by_id.id == organization.id
        print("PASS: organization ID lookup")

    print("\nAll OrganizationRepository asyncio checks passed.")


if __name__ == "__main__":
    asyncio.run(main())
