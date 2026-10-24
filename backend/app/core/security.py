from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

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


def create_access_token(user_id: UUID) -> str:
    now = datetime.now(timezone.utc)

    expires_at = now + timedelta(
        minutes=settings.jwt_access_token_expire_minutes
    )

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expires_at,
        "jti": str(uuid4()),
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> dict:
    return jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[JWT_ALGORITHM],
    )