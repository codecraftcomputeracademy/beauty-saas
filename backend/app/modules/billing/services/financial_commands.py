"""One transaction owns both the financial effect and its replayable result."""
from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import func, select
from app.core.request_context import request_correlation
from app.modules.billing.models.financial_command import FinancialCommand
from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
from app.core.command_intent import canonical_value, fingerprint


async def begin_command(session, current, branch_id, key, kind, target, request):
    digest = fingerprint(kind, target, request)
    lock = int.from_bytes(sha256(f"{current.organization_id}:{key}".encode()).digest()[:8], "big", signed=True)
    await session.execute(select(func.pg_advisory_xact_lock(lock)))
    existing = await session.get(FinancialCommand, (current.organization_id, key))
    if existing:
        if existing.branch_id != branch_id or existing.command_type != kind or existing.request_hash != digest:
            raise HTTPException(409, "This operation key belongs to a different financial request.")
        return digest, existing.response
    return digest, None


async def finish_command(session, current, branch_id, key, kind, digest, result, subject, reason=None, *, domain="billing"):
    session.add(FinancialCommand(organization_id=current.organization_id, idempotency_key=key,
        branch_id=branch_id, actor_user_id=current.user_id, command_type=kind, request_hash=digest, response=result))
    session.add(ConfigurationAuditEvent(organization_id=current.organization_id, branch_id=branch_id,
        actor_user_id=current.user_id, action=kind, scope_type="BRANCH", subject_key=str(subject),
        details={"domain": domain, "request_id": request_correlation.get(), "operation_key": str(key)},
        reason=reason))
    await session.commit()
    return result
