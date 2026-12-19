from decimal import Decimal
from types import SimpleNamespace
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from app.core.command_intent import fingerprint
from app.modules.inventory.api.inventory import StockCountInput, StockCountSessionInput, StockAdjustmentInput
from app.modules.inventory.api.procurement import PurchaseOrderInput, PurchaseOrderUpdate, SupplierUpdate, OrderCloseInput
from app.modules.inventory.services.commands import begin_command, checked_quantity, check_revision, check_version


def test_stock_intent_retains_third_decimal_and_reviewed_revision():
    data = dict(branch_id=uuid4(), product_id=uuid4(), quantity_counted="1.001", reason="Count", idempotency_key=uuid4(), expected_revision=4)
    a = StockCountInput(**data)
    b = StockCountInput(**{**data, "quantity_counted": "1.002"})
    stock_hash = lambda r: fingerprint("COUNT", data["branch_id"], r, quantum=Decimal("0.001"))
    assert stock_hash(a) != stock_hash(b)
    assert stock_hash(a) == stock_hash(StockCountInput(**{**data, "quantity_counted": "1.0010", "idempotency_key": uuid4()}))
    assert stock_hash(a) != stock_hash(StockCountInput(**{**data, "expected_revision": 5}))


def test_count_requires_a_reviewed_revision_on_every_line():
    with pytest.raises(ValidationError, match="expected_revision"):
        StockCountInput(branch_id=uuid4(), product_id=uuid4(), quantity_counted=2, reason="Count", idempotency_key=uuid4())
    with pytest.raises(ValidationError, match="expected_revision"):
        StockCountSessionInput(branch_id=uuid4(), count_number="C1", reason="Count", idempotency_key=uuid4(),
            lines=[{"product_id": uuid4(), "quantity_counted": 2}])


@pytest.mark.parametrize("value", ["-0.001", "100000000000", "NaN", "Infinity"])
def test_aggregate_stock_bounds(value):
    with pytest.raises(HTTPException) as error:
        checked_quantity(Decimal(value))
    assert error.value.status_code == 409


def test_revision_rejects_intervening_activity_even_when_quantity_is_equal():
    with pytest.raises(HTTPException, match="Stock changed"):
        check_revision(SimpleNamespace(revision=6, quantity_on_hand=Decimal("10")), 4)
    check_revision(SimpleNamespace(revision=4), 4)


@pytest.mark.asyncio
async def test_exact_response_replay_and_changed_intent_conflict():
    db = AsyncMock()
    current = SimpleNamespace(organization_id=uuid4())
    branch = uuid4()
    request = StockAdjustmentInput(branch_id=branch, product_id=uuid4(), quantity_delta="0.001", reason="Opening", idempotency_key=uuid4())
    digest = fingerprint("STOCK_ADJUSTED", request.product_id, request, quantum=Decimal("0.001"))
    original = {"id": str(uuid4()), "quantity_after": "12.001"}
    db.get.return_value = SimpleNamespace(branch_id=branch, command_type="STOCK_ADJUSTED", request_hash=digest, response=original)
    assert (await begin_command(db, current, branch, request, "STOCK_ADJUSTED", request.product_id))[1] == original
    request.quantity_delta = Decimal("0.002")
    with pytest.raises(HTTPException) as error:
        await begin_command(db, current, branch, request, "STOCK_ADJUSTED", request.product_id)
    assert error.value.status_code == 409
    db.commit.assert_not_awaited()


@pytest.mark.parametrize("model,field", [(SupplierUpdate, "name"), (SupplierUpdate, "status"), (PurchaseOrderUpdate, "lines"), (PurchaseOrderUpdate, "supplier_id")])
def test_required_updated_fields_cannot_be_null(model, field):
    with pytest.raises(ValidationError):
        model(expected_updated_at=datetime.now(timezone.utc), **{field: None})


def test_stale_purchase_review_rejected():
    now = datetime.now(timezone.utc)
    with pytest.raises(HTTPException):
        check_version(SimpleNamespace(updated_at=now), now-timedelta(seconds=1))
    check_version(SimpleNamespace(updated_at=now), now)
    with pytest.raises(ValidationError):
        OrderCloseInput(expected_updated_at=now, idempotency_key=uuid4(), reason="  ")


def test_purchase_creation_requires_operation_key():
    with pytest.raises(ValidationError, match="idempotency_key"):
        PurchaseOrderInput(branch_id=uuid4(), supplier_id=uuid4(), order_number="PO1",
            lines=[{"product_id": uuid4(), "ordered_quantity": 1}])
