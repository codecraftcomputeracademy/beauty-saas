from uuid import uuid4
from unittest.mock import AsyncMock

import pytest

from app.core.auth_context import CurrentUserContext
from app.modules.authorization.services.authorization_service import AuthorizationService, access_manifest
from app.modules.identity.api.users import my_navigation_access


def test_manifest_does_not_promote_branch_grants_to_organization_authority():
    branch = uuid4()
    result = access_manifest([("CUSTOMER_VIEW", branch), ("ROLE_ASSIGN", branch), ("USER_VIEW", None)])
    assert result["organization_grants"] == ["USER_VIEW"]
    assert result["branch_grants"] == {str(branch): ["CUSTOMER_VIEW", "ROLE_ASSIGN"]}
    assert result["shared_customer_permission_codes"] == ["CUSTOMER_VIEW"]
    assert result["permission_codes"] == ["CUSTOMER_VIEW", "ROLE_ASSIGN", "USER_VIEW"]


def test_manifest_deduplicates_grants_and_preserves_each_scope():
    branch = uuid4()
    result = access_manifest([("CUSTOMER_VIEW", branch), ("CUSTOMER_VIEW", branch), ("CUSTOMER_VIEW", None)])
    assert result["permission_codes"] == ["CUSTOMER_VIEW"]
    assert result["organization_grants"] == ["CUSTOMER_VIEW"]
    assert result["branch_grants"] == {str(branch): ["CUSTOMER_VIEW"]}


def test_empty_access_has_no_authority():
    result = access_manifest([])
    assert not any(result.values())


@pytest.mark.asyncio
async def test_blank_permission_denies_without_database_access():
    session = AsyncMock()
    assert not await AuthorizationService(session).has_permission(uuid4(), uuid4(), "  ")
    session.execute.assert_not_called()


@pytest.mark.asyncio
async def test_me_access_returns_one_coherent_manifest(monkeypatch):
    manifest = access_manifest([("CUSTOMER_VIEW", uuid4())])
    method = AsyncMock(return_value=manifest)
    monkeypatch.setattr(AuthorizationService, "get_access_manifest", method)
    current = CurrentUserContext(user_id=uuid4(), organization_id=uuid4())
    assert await my_navigation_access(current, AsyncMock()) == manifest
    method.assert_awaited_once_with(current.organization_id, current.user_id)
