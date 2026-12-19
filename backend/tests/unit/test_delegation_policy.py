from uuid import uuid4
from unittest.mock import AsyncMock

from fastapi import HTTPException
import pytest

from app.modules.authorization.services.administration_policy import has_delegation_ceiling
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.employee.api.configuration import register_permission


@pytest.mark.asyncio
async def test_delegation_cannot_combine_permissions_from_different_branches(monkeypatch):
    branch_a, branch_b = uuid4(), uuid4()
    manifest = {"organization_grants": ["USER_VIEW"], "branch_grants": {str(branch_a): ["CUSTOMER_VIEW"], str(branch_b): ["ROLE_ASSIGN"]}}
    monkeypatch.setattr(AuthorizationService, "get_access_manifest", AsyncMock(return_value=manifest))
    session = AsyncMock()
    org, user = uuid4(), uuid4()
    assert await has_delegation_ceiling(session, org, user, {"USER_VIEW", "CUSTOMER_VIEW"}, branch_a)
    assert not await has_delegation_ceiling(session, org, user, {"ROLE_ASSIGN", "CUSTOMER_VIEW"}, branch_a)
    assert not await has_delegation_ceiling(session, org, user, {"CUSTOMER_VIEW"}, None)


@pytest.mark.asyncio
async def test_tenant_permission_registration_never_mutates_global_registry():
    session = AsyncMock()
    with pytest.raises(HTTPException) as denied:
        await register_permission({"code": "CUSTOMER_VIEW"}, None, session)
    assert denied.value.status_code == 410
    session.execute.assert_not_called()
    session.commit.assert_not_called()
