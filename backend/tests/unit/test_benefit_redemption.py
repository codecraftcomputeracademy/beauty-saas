from decimal import Decimal as D
from types import SimpleNamespace as NS
from uuid import uuid4
import pytest
import app.model_registry
from fastapi import HTTPException
from pydantic import ValidationError
from app.modules.billing.api.invoices import InvoiceCreate, InvoiceLineIn
from app.modules.billing.api.financial_controls import CreditIn
from app.modules.membership.services.redemption import consume_package, benefit_totals
from app.modules.membership.services.policies import PolicyValues

def ctx(stacking="NONE", funds="1000"):
    package, member, service = uuid4(), uuid4(), uuid4()
    account = NS(id=member, terms={"definition":{"discount_percent":"10"}})
    return {"accounts":{member:account}, "member_id":member, "uses":[], "member_discount":D(0),
        "state":{package:{"components":{str(service):{"quantity":3,"net_value":D("1000"),"tax_value":D(0)}},
                         "redeemable_value":D(funds)},
                 member:{"rules":PolicyValues(discount_stacking=stacking)}}}, package, service

def row(gross="400", prepaid="0", discount="0", product=False):
    return {"branch_service_id":None if product else uuid4(), "quantity":1,
        "unit_price":D(gross), "prepaid_amount":D(prepaid), "discount_amount":D(discount),
        "line_total":D(gross)-D(prepaid)-D(discount)}

def test_package_final_visit_consumes_exact_original_allocation_not_catalogue_price():
    context, package, service = ctx()
    line=NS(package_account_id=package,package_quantity=1)
    for _ in range(3):
        covered,_=consume_package(context,line,service,D("450"))
        assert covered==D("450")
    assert [u["net_value"] for u in context["uses"]]==[D("333.33"),D("333.34"),D("333.33")]
    assert context["state"][package]["redeemable_value"]==0
    with pytest.raises(HTTPException):
        consume_package(context,line,service,D("450"))

def test_part_paid_budget_cannot_cover_an_indivisible_visit():
    context,package,service=ctx(funds="300")
    with pytest.raises(HTTPException):
        consume_package(context,NS(package_account_id=package,package_quantity=1),service,D("400"))
    assert not context["uses"]

def test_service_and_product_total_excludes_prepaid_and_discounts_services_only():
    context,_,_=ctx()
    lines=[row("400","200"),row("100",product=True)]
    assert benefit_totals(context,lines,D("500"),D("200"),D(0),"NONE",D(0),D("18"))==(
        D(0),D("20"),D("50.40"),D("330.40"))
    assert lines[0]["benefit_discount_amount"]==D("20")
    assert "benefit_discount_amount" not in lines[1]

def test_stacked_discount_allocates_bill_discount_before_membership():
    context,_,_=ctx("AFTER_OTHER_DISCOUNTS")
    lines=[row("400",discount="40"),row("100",product=True)]
    result=benefit_totals(context,lines,D("500"),D(0),D("40"),"PERCENT",D("10"),D("18"))
    assert result==(D("46"),D("118.40"),D("68.69"),D("450.29"))
    assert context["member_discount"]==D("32.40")

def test_no_stacking_blocks_other_service_discount():
    context,_,_=ctx()
    with pytest.raises(HTTPException):
        benefit_totals(context,[row(discount="1")],D("400"),D(0),D("1"),"NONE",D(0),D(0))

def test_fully_prepaid_service_has_zero_new_tax_or_member_usage():
    context,_,_=ctx()
    lines=[row("400","400")]
    assert benefit_totals(context,lines,D("400"),D("400"),D(0),"NONE",D(0),D("18"))==(D(0),D(0),D(0),D(0))
    assert context["member_discount"]==0

@pytest.mark.parametrize("amount,quantity",[(0,1),(2,1),(1.5,2),(True,2)])
def test_invalid_covered_quantity_rejected(amount,quantity):
    with pytest.raises(ValidationError):
        InvoiceLineIn(branch_service_id=uuid4(),package_account_id=uuid4(),package_quantity=amount,quantity=quantity)

def test_package_quantity_defaults_to_delivered_quantity_and_retains_intent():
    line=InvoiceLineIn(branch_service_id=uuid4(),package_account_id=uuid4(),quantity=2)
    assert line.package_quantity==2 and line.model_dump()["package_quantity"]==2

def test_plain_service_legacy_intent_omits_new_fields():
    line=InvoiceLineIn(branch_service_id=uuid4(),quantity=1)
    invoice=InvoiceCreate(branch_id=uuid4(),lines=[line],idempotency_key=uuid4()).model_dump(mode="json")
    assert "membership_account_id" not in invoice
    assert "package_account_id" not in invoice["lines"][0]
    assert "package_quantity" not in invoice["lines"][0]

def test_default_credit_preserves_prior_retry_fingerprint():
    data=CreditIn(idempotency_key=uuid4(),reason="Original charge correction",amount="10")
    assert "restore_benefits" not in data.model_dump()
    data.restore_benefits=True
    assert data.model_dump()["restore_benefits"] is True
