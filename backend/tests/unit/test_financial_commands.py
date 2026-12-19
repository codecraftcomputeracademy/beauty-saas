from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from app.modules.billing.api.invoices import InvoiceCreate, PaymentCommandIn, DepositAdjustmentIn, PaymentIn
from app.modules.billing.services.financial_commands import begin_command, fingerprint
from app.modules.billing.services.invoice_calculations import calculate_invoice_totals, calculate_discount


def test_all_financial_commands_require_a_stable_key():
    for model, body in (
        (PaymentCommandIn, {"amount":"200", "method":"CASH"}),
        (DepositAdjustmentIn, {"amount":"200", "reason":"Count correction"}),
        (InvoiceCreate, {"branch_id":uuid4(), "lines":[{"branch_service_id":uuid4(), "quantity":1}]}),
    ):
        with pytest.raises(ValidationError, match="idempotency_key"):
            model(**body)


def test_fingerprint_normalizes_money_but_binds_target_and_intent():
    a = PaymentCommandIn(amount="200", method="CASH", idempotency_key=uuid4())
    b = PaymentCommandIn(amount="200.00", method="CASH", idempotency_key=uuid4())
    assert fingerprint("PAYMENT_RECORDED", "one", a) == fingerprint("PAYMENT_RECORDED", "one", b)
    assert fingerprint("PAYMENT_RECORDED", "one", a) != fingerprint("PAYMENT_RECORDED", "two", a)
    b.amount = Decimal("201")
    assert fingerprint("PAYMENT_RECORDED", "one", a) != fingerprint("PAYMENT_RECORDED", "one", b)


@pytest.mark.asyncio
async def test_committed_command_returns_original_result_and_rejects_changed_request():
    db = AsyncMock()
    current = SimpleNamespace(organization_id=uuid4(), user_id=uuid4())
    branch, key, target = uuid4(), uuid4(), uuid4()
    request = PaymentCommandIn(amount="200", method="CASH", idempotency_key=key)
    digest = fingerprint("PAYMENT_RECORDED", target, request)
    result = {"id":"payment", "paid_amount":"200.00"}
    db.get.return_value = SimpleNamespace(branch_id=branch,command_type="PAYMENT_RECORDED",request_hash=digest,response=result)
    assert (await begin_command(db,current,branch,key,"PAYMENT_RECORDED",target,request))[1] == result
    for changed in (uuid4(), branch):
        if changed == branch:
            request.amount = Decimal("201")
        with pytest.raises(HTTPException) as exc:
            await begin_command(db,current,changed,key,"PAYMENT_RECORDED",target,request)
        assert exc.value.status_code == 409
    db.commit.assert_not_awaited()


@pytest.mark.parametrize("amount,reason", [("0","Correct"),("2","   ")])
def test_deposit_correction_requires_value_and_reason(amount,reason):
    with pytest.raises(ValidationError):
        DepositAdjustmentIn(amount=amount,reason=reason,idempotency_key=uuid4())


@pytest.mark.parametrize("method", ["CARD","UPI","BANK_TRANSFER","OTHER"])
def test_manual_non_cash_tender_has_reference(method):
    with pytest.raises(ValidationError, match="reference"):
        PaymentIn(amount="10",method=method,reference=" ")
    assert PaymentIn(amount="10",method=method,reference=" R123 ").reference == "R123"


@pytest.mark.parametrize("value", ["-1", "NaN", "Infinity", "10000000000"])
def test_discount_rejects_invalid_domain_values(value):
    with pytest.raises(HTTPException):
        calculate_discount(Decimal("100"), "FIXED", Decimal(value))


def test_total_storage_overflow_rejected_before_write():
    with pytest.raises(HTTPException):
        calculate_invoice_totals(Decimal("9999999999.99"),Decimal("0"),"NONE",Decimal("0"),Decimal("1"))
