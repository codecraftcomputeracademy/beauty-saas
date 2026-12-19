"""Interactive workstation-only recovery for the designated organization owner."""
import argparse
import asyncio
from getpass import getpass
from pathlib import Path
import sys
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import select
import app.model_registry
from app.database import AsyncSessionLocal, engine
from app.core.security import hash_password
from app.modules.identity.models.user import User
from app.modules.authorization.services.administration_policy import lock_access_management, audit_access_change


async def recover(organization_id, owner_id, temporary):
    async with AsyncSessionLocal.begin() as session:
        org = await lock_access_management(session, organization_id)
        if org.administrator_user_id != owner_id:
            raise ValueError("The specified account is not this tenant’s designated owner")
        user = await session.scalar(select(User).where(User.organization_id == organization_id,
            User.id == owner_id, User.status == "ACTIVE").with_for_update())
        if user is None:
            raise ValueError("Designated owner is unavailable")
        user.password_hash = hash_password(temporary)
        user.force_password_change = True
        audit_access_change(session, organization_id, None, "OWNER_PASSWORD_RECOVERED", owner_id,
                            after={"source":"operator_console"})


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization-id", type=UUID, required=True)
    parser.add_argument("--owner-id", type=UUID, required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("An interactive terminal is required")
    password = getpass("Temporary owner password: ")
    if not 8 <= len(password) <= 128 or password != getpass("Confirm temporary password: "):
        parser.error("Passwords must match and contain 8 to 128 characters")
    try:
        await recover(args.organization_id, args.owner_id, password)
        print("Owner recovery recorded. Sign in and change the temporary password.")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
