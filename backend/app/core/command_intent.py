"""Stable intent hashing; callers choose their domain precision."""
from datetime import date, datetime
from decimal import Decimal
from hashlib import sha256
import json
from uuid import UUID

def canonical_value(value, quantum=Decimal("0.01")):
    if isinstance(value, Decimal):
        return format(value.quantize(quantum), "f")
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: canonical_value(v, quantum) for k, v in value.items() if k != "idempotency_key"}
    if isinstance(value, (list, tuple)):
        return [canonical_value(v, quantum) for v in value]
    return value


def fingerprint(kind, target, request, quantum=Decimal("0.01")):
    payload = canonical_value(request.model_dump(mode="python"), quantum)
    return sha256(json.dumps([kind, str(target), payload], sort_keys=True, separators=(",", ":")).encode()).hexdigest()


