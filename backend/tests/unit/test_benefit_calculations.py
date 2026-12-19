from datetime import date
from decimal import Decimal as D
import pytest
from fastapi import HTTPException
from app.modules.membership.services.policies import PolicyValues
from app.modules.membership.services.benefit_calculations import (
    exact_money, allocate_money, consume_allocation, package_funding,
    membership_is_funded, membership_discount, remaining_term_days,
    scheduled_pause, cancellation_quote,
)

@pytest.mark.parametrize("bad", [0.1, True, "-1", "NaN", "Infinity", "0.001", "10000000000"])
def test_benefit_amounts_require_exact_supported_money(bad):
    with pytest.raises(HTTPException): exact_money(bad)

def test_allocation_rounding_is_stable_and_preserves_total():
    assert allocate_money("0.02",["1","1","1"]) == [D(".01"),D(".01"),D(".00")]
    result=allocate_money("118.00",["100","200","300"])
    assert result == [D("19.67"),D("39.33"),D("59.00")] and sum(result)==D("118")
    assert allocate_money("0",["0","0"]) == [D("0"),D("0")]
    with pytest.raises(HTTPException):allocate_money("1",["0","0"])

def test_final_redemption_closes_rounding_and_restore_keeps_allocation():
    remaining=D("100"); allocations=[]
    for quantity_left in (3,2,1):
        amount,remaining=consume_allocation(remaining,quantity_left,1)
        allocations.append(amount)
    assert remaining==0 and sum(allocations)==100
    restored=allocations[0]+allocations[2]
    one,left=consume_allocation(restored,2,1)
    two,left=consume_allocation(left,1,1)
    assert one+two==restored and left==0

@pytest.mark.parametrize("quantity", [0,4,True,1.5])
def test_cannot_redeem_invalid_or_excess_quantity(quantity):
    with pytest.raises(HTTPException):consume_allocation("100",3,quantity)

def test_partial_package_activation_and_paid_value_limits_are_distinct():
    assert package_funding("1000","400","100","FULL_PAYMENT")["active"] is False
    assert package_funding("1000","400","100","PAID_VALUE")["redeemable_value"]==300
    assert package_funding("1000","400","100","PART_PAYMENT_FULL_BENEFITS")["redeemable_value"]==900
    assert package_funding("1000","100","200","PAID_VALUE")["redeemable_value"]==0
    assert package_funding("0","0","0","FULL_PAYMENT")["active"] is True

def test_membership_activation_uses_purchased_rule():
    assert not membership_is_funded("500","499.99",True)
    assert membership_is_funded("500","500",True)
    assert membership_is_funded("500","1",False)
    assert not membership_is_funded("500","0",False)
    assert membership_is_funded("0","0",True)

def test_membership_discount_is_after_other_discounts_only_when_allowed():
    assert membership_discount("1000","100","10","AFTER_OTHER_DISCOUNTS")==90
    assert membership_discount("1000","0","10","NONE")==100
    with pytest.raises(HTTPException):membership_discount("1000","100","10","NONE")
    with pytest.raises(HTTPException):membership_discount("100","0","100.01","NONE")

def test_package_cancellation_clears_debt_before_refunding_cash():
    result=cancellation_quote(kind="PACKAGE",sale_total="1000",net_paid="300",consumed_value="100",
                              original_tax="100",rules=PolicyValues())
    assert result["credit"]==900 and result["refund"]==200 and result["tax_credit"]==90
    assert result["balance_due_after"]==0

def test_fee_retains_original_charge_and_does_not_manufacture_funding():
    result=cancellation_quote(kind="PACKAGE",sale_total="1000",net_paid="50",consumed_value="0",
        rules=PolicyValues(package_refund="UNUSED_LESS_FEE",package_cancellation_fee_percent="10"))
    assert result["cancellation_fee"]==100 and result["credit"]==900
    assert result["refund"]==0 and result["balance_due_after"]==50

def test_no_refund_retains_charge_and_original_payment():
    result=cancellation_quote(kind="PACKAGE",sale_total="100",net_paid="60",consumed_value="20",
                              rules=PolicyValues(package_refund="NONE"))
    assert result["credit"]==result["refund"]==0
    assert result["balance_due_after"]==40

def test_membership_first_use_and_unused_day_policies():
    before=PolicyValues(membership_refund="BEFORE_FIRST_USE")
    args=dict(kind="MEMBERSHIP",sale_total="600",net_paid="600",consumed_value="0",duration_days=180,remaining_days=90)
    assert cancellation_quote(**args,rules=before,used_benefits=0)["refund"]==600
    assert cancellation_quote(**args,rules=before,used_benefits=1)["refund"]==0
    rules=PolicyValues(membership_refund="REMAINING_DAYS",membership_cancellation_fee_percent="10")
    result=cancellation_quote(**args,rules=rules,used_benefits=5)
    assert result["eligible_value"]==300 and result["cancellation_fee"]==30 and result["refund"]==270

def test_cancellation_caps_original_remaining_charge_and_tax():
    result=cancellation_quote(kind="PACKAGE",sale_total="118",net_paid="59",consumed_value="0",
        original_tax="18",credited="59",credited_tax="9",rules=PolicyValues())
    assert result["credit"]==59 and result["refund"]==59 and result["tax_credit"]==9

def test_branch_date_term_uses_exclusive_end_and_pause_cap():
    assert remaining_term_days(date(2024,2,28),2,date(2024,2,29))==1
    assert remaining_term_days(date(2024,2,28),2,date(2024,3,1))==0
    assert remaining_term_days(date(2024,2,28),2,date(2024,3,1),1)==1
    assert remaining_term_days(date(2024,3,1),30,date(2024,2,1))==30
    assert scheduled_pause(date(2026,11,29),5,25,30)["resumes_on"]==date(2026,12,4)
    with pytest.raises(HTTPException):scheduled_pause(date(2026,11,29),6,25,30)

@pytest.mark.parametrize("values", [
    {"net_paid":"101"}, {"credited":"101"}, {"consumed_value":"101"},
    {"original_tax":"101"}, {"credited_tax":"1"},
    {"credited":"1","credited_tax":"2","original_tax":"18","net_paid":"99"},
])
def test_inconsistent_original_financial_values_rejected(values):
    args=dict(kind="PACKAGE",sale_total="100",net_paid="100",consumed_value="0",rules=PolicyValues())
    with pytest.raises(HTTPException):cancellation_quote(**{**args,**values})
