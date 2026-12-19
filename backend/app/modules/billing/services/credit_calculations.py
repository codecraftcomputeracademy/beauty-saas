from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from app.modules.billing.services.invoice_calculations import CENT, validate_money


def calculate_credit(sale_total, original_tax, credited, credited_tax, due, amount):
    for value in (sale_total, original_tax, credited, credited_tax, due, amount):
        validate_money(value)
    if amount <= 0 or sale_total <= 0 or amount > sale_total - credited:
        raise HTTPException(422, "Credit must be positive and cannot exceed the remaining original sale")
    cumulative_tax = (original_tax * (credited + amount) / sale_total).quantize(CENT, rounding=ROUND_HALF_UP)
    return cumulative_tax - credited_tax, max(Decimal("0.00"), amount - due)
