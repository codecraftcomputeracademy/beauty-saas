"""Atomic stock effects, original responses and correlated audit evidence."""
from decimal import Decimal
from hashlib import sha256
from fastapi import HTTPException
from sqlalchemy import func, select
from app.core.command_intent import fingerprint
from app.core.request_context import request_correlation
from app.modules.inventory.models.command import InventoryCommand
from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent

PERMISSIONS = {
    "STOCK_ADJUSTED": "INVENTORY_ADJUST", "STOCK_COUNTED": "INVENTORY_ADJUST",
    "STOCK_COUNT_SESSION": "INVENTORY_ADJUST", "STOCK_TRANSFERRED": "INVENTORY_TRANSFER",
    "ORDER_CREATED": "PURCHASE_ORDER_CREATE", "ORDER_CLOSED": "PURCHASE_ORDER_CANCEL",
    "GOODS_RECEIVED": "PURCHASE_ORDER_RECEIVE", "SUPPLIER_RETURNED": "SUPPLIER_RETURN_CREATE",
}

async def lock_command(session, organization_id, key):
    lock = int.from_bytes(sha256(f"inventory:{organization_id}:{key}".encode()).digest()[:8], "big", signed=True)
    await session.execute(select(func.pg_advisory_xact_lock(lock)))

async def begin_command(session, current, branch_id, request, kind, target):
    digest = fingerprint(kind, target, request, quantum=Decimal("0.001"))
    await lock_command(session, current.organization_id, request.idempotency_key)
    existing = await session.get(InventoryCommand, (current.organization_id, request.idempotency_key))
    if existing:
        if existing.branch_id != branch_id or existing.command_type != kind or existing.request_hash != digest:
            raise HTTPException(409, "This operation key belongs to a different inventory request.")
        return digest, existing.response
    return digest, None

def audit(session, current, branch_id, kind, subject, reason=None, key=None):
    session.add(ConfigurationAuditEvent(organization_id=current.organization_id, branch_id=branch_id,
        actor_user_id=current.user_id, action=kind, scope_type="BRANCH" if branch_id else "ORGANIZATION",
        subject_key=str(subject), reason=reason,
        details={"domain": "inventory", "request_id": request_correlation.get(), "operation_key": str(key) if key else None}))

async def finish_command(session, current, branch_id, request, kind, digest, result, subject):
    session.add(InventoryCommand(organization_id=current.organization_id, idempotency_key=request.idempotency_key,
        branch_id=branch_id, destination_branch_id=getattr(request, "destination_branch_id", None),
        actor_user_id=current.user_id, command_type=kind, request_hash=digest, response=result))
    audit(session, current, branch_id, kind, subject, getattr(request, "reason", None), request.idempotency_key)
    await session.commit()
    return result

def checked_quantity(value):
    if not value.is_finite() or value < 0 or value > Decimal("99999999999.999"):
        raise HTTPException(409, "The resulting stock quantity is outside the supported range.")
    return value

def check_revision(balance, expected):
    if balance.revision != expected:
        raise HTTPException(409, "Stock changed after this count was reviewed. Refresh stock and recount before posting.")

def check_version(row, expected):
    if row.updated_at != expected:
        raise HTTPException(409, "This record changed after you opened it. Refresh and review before saving.")
