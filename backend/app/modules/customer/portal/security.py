"""Customer-only credential helpers; no staff token or role reuse."""
from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID
import base64
import hashlib
import hmac
import re
import secrets

import jwt

from app.core.config import settings
from app.core.security import hash_password, verify_password

ISSUER = "beauty-customer-identity"
AUDIENCE = "beauty-customer-portal"


@dataclass(frozen=True)
class CustomerPrincipal:
    organization_id: UUID
    customer_id: UUID
    account_id: UUID
    session_id: UUID


def login_key(value: str) -> str:
    """Login identifiers are independent of mutable CRM contact values."""
    value = value.strip()
    if re.fullmatch(r"\+?[0-9() .-]+", value):
        digits = re.sub(r"[^0-9]", "", value)
        if digits.startswith("00"):
            digits = digits[2:]
        if not 7 <= len(digits) <= 15:
            raise ValueError("Use 7 to 15 phone digits, including any country code")
        return digits
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]{2,63}", value):
        raise ValueError("Use a mobile number or a username starting with a letter (3–64 characters)")
    return value.lower()


def _key(purpose: str) -> bytes:
    return hmac.new(settings.jwt_secret_key.encode(), ("customer-portal:" + purpose).encode(), hashlib.sha256).digest()


def proof_digest(purpose: str, organization_id: UUID, account_id: UUID, value: str) -> str:
    material = f"{organization_id}:{account_id}:{value}".encode()
    return hmac.new(_key(purpose), material, hashlib.sha256).hexdigest()


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_recovery_code() -> str:
    code = base64.b32encode(secrets.token_bytes(20)).decode("ascii")
    return "-".join(code[i:i + 4] for i in range(0, len(code), 4))


def recovery_digest(organization_id: UUID, account_id: UUID, value: str) -> str:
    normalized = value.strip().replace("-", "").replace(" ", "").upper()
    if not re.fullmatch(r"[A-Z2-7]{32}", normalized):
        # Invalid syntax must not match any legitimate issued code.
        normalized = "invalid-recovery-code"
    return proof_digest("saved-recovery", organization_id, account_id, normalized)


def matches(actual: str | None, candidate: str) -> bool:
    return hmac.compare_digest(actual or ("0" * 64), candidate)


def create_portal_token(principal: CustomerPrincipal, expires_at: datetime) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({
        "sub": str(principal.account_id), "org": str(principal.organization_id),
        "customer": str(principal.customer_id), "jti": str(principal.session_id),
        "iat": now, "nbf": now, "exp": expires_at, "iss": ISSUER, "aud": AUDIENCE,
    }, _key("session-signing"), algorithm=settings.jwt_algorithm)


def decode_portal_token(token: str) -> CustomerPrincipal:
    payload = jwt.decode(token, _key("session-signing"), algorithms=[settings.jwt_algorithm],
        issuer=ISSUER, audience=AUDIENCE,
        options={"require": ["sub", "org", "customer", "jti", "iat", "nbf", "exp", "iss", "aud"]})
    try:
        return CustomerPrincipal(
            organization_id=UUID(payload["org"]), customer_id=UUID(payload["customer"]),
            account_id=UUID(payload["sub"]), session_id=UUID(payload["jti"]))
    except (ValueError, TypeError, AttributeError) as exc:
        raise jwt.InvalidTokenError("Invalid customer session") from exc
