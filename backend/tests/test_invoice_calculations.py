from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.modules.billing.services.invoice_calculations import calculate_discount, calculate_invoice_totals


def test_fixed_invoice_discount_tax_is_calculated_after_discount():
    bill_discount, discount, tax, total = calculate_invoice_totals(
        Decimal("1000.00"), Decimal("0.00"), "FIXED", Decimal("100.00"), Decimal("18.00"),
    )
    assert (bill_discount, discount, tax, total) == (
        Decimal("100.00"), Decimal("100.00"), Decimal("162.00"), Decimal("1062.00"),
    )


def test_percentage_discount_rounds_to_cents():
    assert calculate_discount(Decimal("199.99"), "PERCENT", Decimal("12.5")) == Decimal("25.00")


def test_line_and_invoice_discounts_are_accumulated():
    bill_discount, discount, tax, total = calculate_invoice_totals(
        Decimal("200.00"), Decimal("20.00"), "PERCENT", Decimal("10.00"), Decimal("5.00"),
    )
    assert (bill_discount, discount, tax, total) == (
        Decimal("18.00"), Decimal("38.00"), Decimal("8.10"), Decimal("170.10"),
    )


@pytest.mark.parametrize("discount_type,value", [("FIXED", "100.01"), ("PERCENT", "100.01")])
def test_discount_cannot_exceed_item_subtotal(discount_type, value):
    with pytest.raises(HTTPException) as exc:
        calculate_discount(Decimal("100.00"), discount_type, Decimal(value))
    assert exc.value.status_code == 422


def test_tax_rate_is_bounded():
    with pytest.raises(HTTPException) as exc:
        calculate_invoice_totals(Decimal("100"), Decimal("0"), "NONE", Decimal("0"), Decimal("100.01"))
    assert exc.value.status_code == 422
