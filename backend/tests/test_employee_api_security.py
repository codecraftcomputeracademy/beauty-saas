
from fastapi import HTTPException, status
from fastapi.testclient import TestClient

from main import app
from app.modules.employee.api.employees import router


def test_list_employees_requires_authentication():
    with TestClient(app) as client:
        response = client.get(
            "/employees",
            headers={"Host": "test-beauty.localhost"},
        )

    assert response.status_code == 401, (
        f"Expected 401 Unauthorized, got {response.status_code}: "
        f"{response.text}"
    )

    print("PASS: unauthenticated employee list request returns 401")


def test_create_employee_denies_missing_permission():
    # Find the exact permission dependency registered on POST /employees.
    create_route = next(
        route
        for route in router.routes
        if getattr(route, "path", None) == "/employees"
        and "POST" in getattr(route, "methods", set())
    )

    permission_dependency = next(
        dependency.call
        for dependency in create_route.dependant.dependencies
        if getattr(dependency.call, "__name__", "") == "dependency"
    )

    async def deny_permission():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission denied",
        )

    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[permission_dependency] = deny_permission

    try:
        with TestClient(app) as client:
            response = client.post(
                "/employees",
                headers={"Host": "test-beauty.localhost"},
                json={
                    "employee_code": "SECURITY-TEST-001",
                    "first_name": "Security",
                    "last_name": "Test",
                    "status": "ACTIVE",
                },
            )

        assert response.status_code == 403, (
            f"Expected 403 Forbidden, got {response.status_code}: "
            f"{response.text}"
        )

        print("PASS: denied employee creation returns 403")
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


if __name__ == "__main__":
    test_list_employees_requires_authentication()
    test_create_employee_denies_missing_permission()
    print("\nEmployee API security tests passed.")
