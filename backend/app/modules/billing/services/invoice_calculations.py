from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException

CENT = Decimal("0.01")


def calculate_discount(base: Decimal, discount_type: str, value: Decimal) -> Decimal:
    base = base.quantize(CENT, rounding=ROUND_HALF_UP)
    value = value.quantize(CENT, rounding=ROUND_HALF_UP)
    if discount_type == "NONE":
        return Decimal("0.00")
    if discount_type == "PERCENT":
        if value > 100:
            raise HTTPException(status_code=422, detail="Percentage discount must be between 0 and 100")
        amount = (base * value / Decimal("100")).quantize(CENT, rounding=ROUND_HALF_UP)
    elif discount_type == "FIXED":
        amount = value
    else:
        raise HTTPException(status_code=422, detail="Discount type must be NONE, FIXED, or PERCENT")
    if amount > base:
        raise HTTPException(status_code=422, detail="Discount cannot exceed the item or invoice subtotal")
    return amount


def calculate_invoice_totals(
    subtotal: Decimal,
    line_discount: Decimal,
    discount_type: str,
    discount_value: Decimal,
    tax_rate_percent: Decimal,
) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    if not Decimal("0") <= tax_rate_percent <= Decimal("100"):
        raise HTTPException(status_code=422, detail="Tax rate must be between 0 and 100")
    bill_discount = calculate_discount(subtotal - line_discount, discount_type, discount_value)
    total_discount = (line_discount + bill_discount).quantize(CENT, rounding=ROUND_HALF_UP)
    taxable = (subtotal - total_discount).quantize(CENT, rounding=ROUND_HALF_UP)
    tax = (taxable * tax_rate_percent / Decimal("100")).quantize(CENT, rounding=ROUND_HALF_UP)
    return bill_discount, total_discount, tax, (taxable + tax).quantize(CENT, rounding=ROUND_HALF_UP)
