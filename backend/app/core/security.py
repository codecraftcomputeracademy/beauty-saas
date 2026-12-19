from datetime import datetime, timezone
from uuid import UUID

import jwt
from argon2 import PasswordHasher

from app.core.config import settings


_password_hasher = PasswordHasher()

JWT_ALGORITHM = settings.jwt_algorithm


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Password is required")

    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if not password:
        return False

    if not password_hash:
        return False

    try:
        return _password_hasher.verify(password_hash, password)
    except Exception:
        return False


def create_access_token(user_id: UUID, organization_id: UUID, session_id: UUID, expires_at: datetime) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({
        "sub": str(user_id), "org": str(organization_id), "jti": str(session_id),
        "iat": now, "nbf": now, "exp": expires_at, "iss": "beauty-identity", "aud": "beauty-api",
    }, settings.jwt_secret_key, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token, settings.jwt_secret_key, algorithms=[JWT_ALGORITHM],
        issuer="beauty-identity", audience="beauty-api",
        options={"require": ["sub", "org", "jti", "iat", "nbf", "exp", "iss", "aud"]},
    )
