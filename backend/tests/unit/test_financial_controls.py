from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace
from uuid import uuid4
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from app.modules.billing.services.credit_calculations import calculate_credit
from app.modules.billing.services.business_day import day_bounds
from app.modules.billing.api.financial_controls import CloseIn, CreditIn
from app.modules.billing.api.invoices import InvoiceCreate, _refresh_invoice_status


def test_partial_credits_preserve_total_tax_to_last_cent():
    credited = tax = D("0")
    for amount in [D("0.01"), D("33.33"), D("50.00"), D("34.66")]:
        delta, refund = calculate_credit(D("118"),D("18"),credited,tax,D("0"),amount)
        credited += amount
        tax += delta
        assert refund == amount
    assert tax == D("18")


def test_credit_first_reduces_unpaid_balance():
    assert calculate_credit(D("118"),D("18"),D("0"),D("0"),D("68"),D("80")) == (D("12.20"),D("12"))
    with pytest.raises(HTTPException):
        calculate_credit(D("118"),D("18"),D("100"),D("15.25"),D("0"),D("19"))


@pytest.mark.parametrize("day,hours", [(date(2026,3,8),23),(date(2026,11,1),25)])
def test_close_day_bounds_follow_branch_dst(day,hours):
    start,end=day_bounds(SimpleNamespace(timezone="America/New_York"),day)
    assert (end-start).total_seconds()==hours*3600


@pytest.mark.parametrize("bad", [{"CASH":"1"}, {"CASH":"-1","CARD":"0","UPI":"0","BANK_TRANSFER":"0","OTHER":"0"},
    {"CASH":"0","CARD":"0.001","UPI":"0","BANK_TRANSFER":"0","OTHER":"0"}])
def test_close_rejects_incomplete_or_invalid_tender_counts(bad):
    with pytest.raises(ValidationError):
        CloseIn(idempotency_key=uuid4(),preview_fingerprint="a"*64,opening_float="0",counted=bad)


def test_credit_returns_cannot_duplicate_original_payment():
    payment=uuid4()
    with pytest.raises(ValidationError):
        CreditIn(idempotency_key=uuid4(),reason="Customer return",amount="100",
            returns=[{"payment_id":payment,"amount":"50"},{"payment_id":payment,"amount":"50"}])


def test_balance_transfer_requires_reviewed_invoices_and_amount():
    with pytest.raises(ValidationError):
        InvoiceCreate(branch_id=uuid4(),idempotency_key=uuid4(),carry_forward_balance=True)
    request=InvoiceCreate(branch_id=uuid4(),idempotency_key=uuid4(),carry_forward_balance=True,
        balance_invoice_ids=[uuid4()],expected_carried_balance="100")
    assert request.tax_rate_percent is None


@pytest.mark.parametrize("credit,paid,status", [("50","0","UNPAID"),("50","50","PAID"),("100","0","CREDITED"),("0","20","PARTIALLY_PAID")])
def test_invoice_status_uses_net_charge_and_net_payments(credit,paid,status):
    invoice=SimpleNamespace(total_amount=D("100"),credited_amount=D(credit),paid_amount=D(paid),transferred_amount=D("0"),status="UNPAID")
    _refresh_invoice_status(invoice)
    assert invoice.status==status
