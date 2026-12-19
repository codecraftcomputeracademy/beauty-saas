"""Read-only pre/post rollout report. Outputs tenant, user and scope IDs only."""
import asyncio
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from sqlalchemy import select, text
import app.model_registry
from app.database import AsyncSessionLocal, engine
from app.modules.organization.models.organization import Organization
from app.modules.identity.models.user import User
from app.modules.authorization.services.authorization_service import AuthorizationService


async def report():
    interesting = {"ROLE_ASSIGN","ROLE_VIEW","ROLE_MANAGE","ROLE_PERMISSION_MANAGE","USER_UPDATE","USER_PASSWORD_RESET"}
    rows = []
    async with AsyncSessionLocal() as db:
        await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
        version = await db.scalar(text("SELECT version_num FROM alembic_version"))
        people = await db.execute(select(User.id, User.organization_id, Organization.administrator_user_id)
            .join(Organization, Organization.id == User.organization_id).order_by(User.organization_id, User.id))
        for user_id, tenant, owner in people:
            grants = await AuthorizationService(db).get_access_manifest(tenant, user_id)
            org = sorted(set(grants["organization_grants"]) & interesting)
            branch = {bid:sorted(set(codes) & interesting) for bid,codes in grants["branch_grants"].items() if set(codes) & interesting}
            if org or branch or user_id == owner:
                rows.append({"tenant":str(tenant), "account":str(user_id), "owner":user_id == owner,
                             "organization":org, "branches":branch})
    return {"revision":version, "administrative_accounts":rows}


async def main():
    try:
        print(json.dumps(await report(),indent=2))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
