"""Deterministic benefit arithmetic, shared with the existing billing rules.

Amounts are original purchase allocations, not current catalogue prices.
This module does not post money, mutate entitlements or authorize actions.
"""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation, ROUND_FLOOR, ROUND_HALF_UP
from fastapi import HTTPException
from app.modules.billing.services.invoice_calculations import CENT, validate_money, calculate_discount
from app.modules.billing.services.credit_calculations import calculate_credit
from app.modules.membership.services.policies import PolicyValues

ZERO = Decimal("0.00")


def exact_money(value):
    if isinstance(value, (float, bool)):
        raise HTTPException(422, "Use an exact decimal amount")
    try:
        value = Decimal(value)
    except (InvalidOperation, ValueError, TypeError) as error:
        raise HTTPException(422, "Invalid decimal amount") from error
    validate_money(value)
    if value.quantize(CENT) != value:
        raise HTTPException(422, "Amounts must have at most two decimal places")
    return value.quantize(CENT)


def whole(value, label, minimum=0, maximum=1000000):
    if type(value) is not int or not minimum <= value <= maximum:
        raise HTTPException(422, f"{label} must be a whole number between {minimum} and {maximum}")
    return value


def allocate_money(total, weights):
    """Largest remainder, stable input-order tie break; sums to the exact total."""
    total = exact_money(total)
    weights = [exact_money(weight) for weight in weights]
    if not weights or sum(weights) == 0:
        if total == 0:
            return [ZERO for _ in weights]
        raise HTTPException(422, "A positive amount needs a positive allocation basis")
    cents = int(total / CENT)
    denominator = sum(weights)
    exact = [Decimal(cents) * weight / denominator for weight in weights]
    floors = [int(value.to_integral_value(rounding=ROUND_FLOOR)) for value in exact]
    residual = cents - sum(floors)
    order = sorted(range(len(weights)), key=lambda index: (-(exact[index] - floors[index]), index))
    for index in order[:residual]:
        floors[index] += 1
    return [(Decimal(value) * CENT).quantize(CENT) for value in floors]


def consume_allocation(remaining_value, remaining_quantity, quantity):
    """Consume from remaining original allocation; final use closes every cent."""
    remaining_value = exact_money(remaining_value)
    whole(remaining_quantity, "Remaining quantity", 1)
    whole(quantity, "Quantity", 1, remaining_quantity)
    used = (remaining_value * quantity / remaining_quantity).quantize(CENT, rounding=ROUND_HALF_UP)
    return used, remaining_value - used


def package_funding(sale_total, net_paid, consumed_value, activation):
    sale_total, net_paid, consumed_value = map(exact_money, (sale_total, net_paid, consumed_value))
    if net_paid > sale_total or consumed_value > sale_total:
        raise HTTPException(409, "Funding or consumption exceeds the purchased value")
    remaining = sale_total - consumed_value
    if activation == "FULL_PAYMENT":
        active = net_paid == sale_total
        budget = remaining if active else ZERO
    elif activation == "PAID_VALUE":
        active = net_paid > 0 or sale_total == 0
        budget = max(ZERO, net_paid - consumed_value) if active else ZERO
    elif activation == "PART_PAYMENT_FULL_BENEFITS":
        active = net_paid > 0 or sale_total == 0
        budget = remaining if active else ZERO
    else:
        raise HTTPException(422, "Unknown package activation policy")
    return {"active": active, "redeemable_value": budget, "balance_due": sale_total - net_paid}


def membership_is_funded(sale_total, net_paid, full_payment_required):
    sale_total, net_paid = map(exact_money, (sale_total, net_paid))
    if type(full_payment_required) is not bool or net_paid > sale_total:
        raise HTTPException(422, "Invalid membership funding inputs")
    return net_paid == sale_total if full_payment_required else (net_paid > 0 or sale_total == 0)


def membership_discount(service_charge, other_discount, percentage, stacking):
    service_charge, other_discount, percentage = map(exact_money, (service_charge, other_discount, percentage))
    if other_discount > service_charge:
        raise HTTPException(422, "Existing discounts exceed the service charge")
    if stacking not in {"NONE", "AFTER_OTHER_DISCOUNTS"}:
        raise HTTPException(422, "Unknown discount stacking policy")
    if stacking == "NONE" and other_discount:
        raise HTTPException(422, "Choose the membership benefit or other discounts for these services")
    return calculate_discount(service_charge - other_discount, "PERCENT", percentage)


def remaining_term_days(started_on, duration_days, on_date, extension_days=0):
    whole(duration_days, "Validity days", 1, 3650)
    whole(extension_days, "Extension days", 0, 365)
    if type(started_on) is not date or type(on_date) is not date:
        raise HTTPException(422, "Use branch-local calendar dates")
    exclusive_end = started_on + timedelta(days=duration_days + extension_days)
    return min(duration_days, max(0, (exclusive_end - on_date).days))


def scheduled_pause(started_on, requested_days, previously_used_days, maximum_days):
    if type(started_on) is not date:
        raise HTTPException(422, "Use the selling branch's calendar date")
    whole(maximum_days, "Pause allowance", 1, 365)
    whole(previously_used_days, "Used pause days", 0, maximum_days)
    whole(requested_days, "Requested pause days", 1, maximum_days)
    if requested_days + previously_used_days > maximum_days:
        raise HTTPException(422, "The purchased pause allowance would be exceeded")
    return {"starts_on": started_on, "resumes_on": started_on + timedelta(days=requested_days)}


def cancellation_quote(*, kind, sale_total, net_paid, consumed_value, rules: PolicyValues,
                       original_tax=ZERO, credited=ZERO, credited_tax=ZERO,
                       used_benefits=0, duration_days=1, remaining_days=1):
    """Credit first clears original debt, then returns excess original funding.

The cancellation fee retains part of the original charge; it is not an extra
debit. Tax allocation reuses the governed cumulative invoice-credit formula.
"""
    sale_total, net_paid, consumed_value, original_tax, credited, credited_tax = map(
        exact_money, (sale_total, net_paid, consumed_value, original_tax, credited, credited_tax))
    whole(used_benefits, "Benefit uses")
    if (credited > sale_total or original_tax > sale_total or credited_tax > min(original_tax, credited)
            or net_paid > sale_total - credited or consumed_value > sale_total):
        raise HTTPException(409, "Original invoice and benefit values do not reconcile")
    remaining_charge = sale_total - credited
    due = remaining_charge - net_paid
    fee_percent = ZERO
    if kind == "PACKAGE":
        if rules.package_refund == "NONE":
            eligible = ZERO
        else:
            eligible = max(ZERO, sale_total - consumed_value)
            if rules.package_refund == "UNUSED_LESS_FEE":
                fee_percent = rules.package_cancellation_fee_percent
    elif kind == "MEMBERSHIP":
        whole(duration_days, "Validity days", 1, 3650)
        whole(remaining_days, "Remaining days", 0, duration_days)
        if rules.membership_refund == "NONE":
            eligible = ZERO
        elif rules.membership_refund == "BEFORE_FIRST_USE":
            eligible = sale_total if used_benefits == 0 else ZERO
        else:
            eligible = (sale_total * remaining_days / duration_days).quantize(CENT, rounding=ROUND_HALF_UP)
        fee_percent = rules.membership_cancellation_fee_percent
    else:
        raise HTTPException(422, "Unknown benefit type")
    eligible = min(eligible, remaining_charge)
    fee = calculate_discount(eligible, "PERCENT", fee_percent)
    credit = eligible - fee
    tax_credit, refund = (calculate_credit(sale_total, original_tax, credited, credited_tax, due, credit)
                          if credit > 0 else (ZERO, ZERO))
    if refund > net_paid:
        raise HTTPException(409, "Refund exceeds original net funding")
    return {"eligible_value": eligible, "cancellation_fee": fee, "credit": credit,
            "tax_credit": tax_credit, "refund": refund,
            "balance_due_after": max(ZERO, due - credit)}
