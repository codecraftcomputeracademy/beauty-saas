from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from main import app
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.authorization.services.authorization_service import AuthorizationService
from app.modules.identity.services.user_management_service import UserManagementService


@pytest.fixture
def user_view_client(monkeypatch):
    context = CurrentUserContext(user_id=uuid4(), organization_id=uuid4())
    branch = SimpleNamespace(id=uuid4(), code="A", name="Branch A", status="ACTIVE")
    result = Mock()
    result.all.return_value = [branch]
    session = AsyncMock()
    session.execute.return_value = result

    async def current():
        return context

    async def database():
        yield session

    permission = AsyncMock(side_effect=lambda organization_id, user_id, permission_code, branch_id=None: permission_code == "USER_VIEW")
    monkeypatch.setattr(AuthorizationService, "has_permission", permission)
    monkeypatch.setattr(AuthorizationService, "get_access_manifest", AsyncMock(return_value={"permission_codes": ["USER_VIEW"], "organization_grants": ["USER_VIEW"]}))
    monkeypatch.setattr(UserManagementService, "list_users", AsyncMock(return_value=[]))
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_user_context] = current
    app.dependency_overrides[get_db_session] = database
    try:
        with TestClient(app) as client:
            yield client, session, permission
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_user_view_can_load_users_and_scope_labels_without_hr_or_role_assignment(user_view_client):
    client, _, permission = user_view_client
    assert client.get("/users").status_code == 200
    response = client.get("/role-assignments/branches")
    assert response.status_code == 200
    assert set(response.json()[0]) == {"id", "code", "name", "status"}
    assert all(call.kwargs["permission_code"] == "USER_VIEW" for call in permission.await_args_list)
    assert client.get("/role-assignments/roles").status_code == 403


def test_scope_labels_still_require_user_view(user_view_client):
    client, session, permission = user_view_client
    permission.side_effect = None
    permission.return_value = False
    assert client.get("/role-assignments/branches").status_code == 403
    session.execute.assert_not_called()
