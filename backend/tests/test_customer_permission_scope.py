from uuid import uuid4

from app.modules.authorization.services.authorization_service import grants_shared_customer_scope


def test_customer_access_accepts_permission_for_one_of_active_branches():
    branch, other_branch = uuid4(), uuid4()
    assert grants_shared_customer_scope(False, {branch, other_branch}, {branch})


def test_customer_access_rejects_inactive_or_unassigned_branch_grant():
    active_branch, inactive_branch = uuid4(), uuid4()
    assert not grants_shared_customer_scope(False, {active_branch}, {inactive_branch})


def test_customer_access_preserves_organization_wide_grants_without_branches():
    assert grants_shared_customer_scope(True, set(), set())
