import asyncio

from fastapi import HTTPException

from app.database import AsyncSessionLocal, engine
import app.model_registry  # noqa: F401

from app.modules.identity.api.authentication import login
from app.modules.identity.schemas.login import LoginRequest


HOSTNAME = "test-beauty.localhost"
USERNAME = "authorization_test_user"
PASSWORD = "Test@12345"


async def test_successful_login():
    async with AsyncSessionLocal() as session:
        request = LoginRequest(
            hostname=HOSTNAME,
            username=USERNAME,
            password=PASSWORD,
        )

        result = await login(
            request=request,
            session=session,
        )

        assert result.access_token
        assert result.token_type == "bearer"
        assert result.user_id is not None
        assert result.organization_id is not None

        print("Successful login API: PASS")
        print(f"User ID: {result.user_id}")
        print(f"Organization ID: {result.organization_id}")


async def test_wrong_password():
    async with AsyncSessionLocal() as session:
        request = LoginRequest(
            hostname=HOSTNAME,
            username=USERNAME,
            password="WrongPassword@123",
        )

        try:
            await login(
                request=request,
                session=session,
            )

            print("Wrong password API: FAIL")
            print("ERROR: Invalid password was accepted")

        except HTTPException as exc:
            assert exc.status_code == 401
            assert exc.detail == "Authentication failed"

            print("Wrong password API: PASS")
            print(f"Status: {exc.status_code}")
            print(f"Detail: {exc.detail}")


async def test_unknown_hostname():
    async with AsyncSessionLocal() as session:
        request = LoginRequest(
            hostname="unknown-beauty.localhost",
            username=USERNAME,
            password=PASSWORD,
        )

        try:
            await login(
                request=request,
                session=session,
            )

            print("Unknown hostname API: FAIL")
            print("ERROR: Unknown hostname was accepted")

        except HTTPException as exc:
            assert exc.status_code == 401
            assert exc.detail == "Authentication failed"

            print("Unknown hostname API: PASS")


async def test_unknown_username():
    async with AsyncSessionLocal() as session:
        request = LoginRequest(
            hostname=HOSTNAME,
            username="does.not.exist",
            password=PASSWORD,
        )

        try:
            await login(
                request=request,
                session=session,
            )

            print("Unknown username API: FAIL")
            print("ERROR: Unknown username was accepted")

        except HTTPException as exc:
            assert exc.status_code == 401
            assert exc.detail == "Authentication failed"

            print("Unknown username API: PASS")


async def test_case_insensitive_username_login():
    async with AsyncSessionLocal() as session:
        request = LoginRequest(
            hostname=HOSTNAME,
            username=USERNAME.upper(),
            password=PASSWORD,
        )

        result = await login(
            request=request,
            session=session,
        )

        assert result.access_token
        assert result.user_id is not None

        print("Case-insensitive username login API: PASS")


async def main():
    try:
        print("=" * 60)
        print("AUTHENTICATION API TESTS")
        print("=" * 60)

        await test_successful_login()
        await test_wrong_password()
        await test_unknown_hostname()
        await test_unknown_username()
        await test_case_insensitive_username_login()

        print("\n" + "=" * 60)
        print("ALL AUTHENTICATION API TESTS PASSED")
        print("=" * 60)

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())