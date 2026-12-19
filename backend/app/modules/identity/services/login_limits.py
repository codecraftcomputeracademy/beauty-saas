"""Shared fixed-window budgets. Only keyed digests of login identifiers are stored."""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import math

from sqlalchemy import case, delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.modules.identity.models.security_session import LoginAttemptBucket, UserSession


class LoginRateLimit(Exception):
    def __init__(self, retry_after):
        self.retry_after = retry_after


async def consume(session, identifiers, maximum):
    raw = json.dumps(identifiers, ensure_ascii=False, separators=(",", ":")).encode()
    key = hmac.new(settings.jwt_secret_key.encode(), raw, hashlib.sha256).hexdigest()
    bucket = LoginAttemptBucket
    now = func.statement_timestamp()
    end = now + timedelta(seconds=settings.login_window_seconds)
    expired = bucket.expires_at <= now
    statement = insert(bucket).values(key=key, attempts=1, expires_at=end)
    statement = statement.on_conflict_do_update(index_elements=[bucket.key], set_={
        "attempts": case((expired, 1), else_=func.least(bucket.attempts + 1, maximum + 1)),
        "expires_at": case((expired, end), else_=bucket.expires_at),
    }).returning(bucket.attempts, bucket.expires_at)
    attempts, expiry = (await session.execute(statement)).one()
    if attempts > maximum:
        await session.commit()
        raise LoginRateLimit(max(1, math.ceil((expiry - datetime.now(timezone.utc)).total_seconds())))


async def check_login_budget(session, peer, hostname, username):
    for model, key in ((LoginAttemptBucket, LoginAttemptBucket.key), (UserSession, UserSession.id)):
        stale = select(key).where(model.expires_at <= func.now()).order_by(model.expires_at).limit(32).with_for_update(skip_locked=True)
        await session.execute(delete(model).where(key.in_(stale)).execution_options(synchronize_session=False))
    await consume(session, ["peer", peer], settings.login_peer_limit)
    await consume(session, ["account", hostname.strip().lower(), username.strip().lower()], settings.login_account_limit)
    await session.commit()
