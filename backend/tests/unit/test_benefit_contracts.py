from copy import deepcopy
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
import json
from hashlib import sha256
import pytest
import app.model_registry
from fastapi import HTTPException
from pydantic import ValidationError
from app.core.command_intent import canonical_value, fingerprint
from app.modules.billing.api.invoices import InvoiceCreate
from app.modules.membership.api.accounts import BranchExceptionIn, PauseIn
from app.modules.membership.api.corrections import CancelIn, cancellation_document
from app.modules.membership.schemas.purchases import BenefitPurchaseIn
from app.modules.membership.services.contract_state import project_state, term_state
from app.modules.membership.services.policies import PolicyValues
from app.modules.membership.services.purchases import assert_reviewed_quote, activate_if_funded, validated_plan

def contract(kind="MEMBERSHIP", paid="1000", rules=None, started=date(2026,12,1)):
    account=SimpleNamespace(id=uuid4(),organization_id=uuid4(),selling_branch_id=uuid4(),kind=kind,
        status="OPEN",currency_code="INR",started_on=started,revision=1,
        terms={"total_amount":"1000","selling_timezone":"Asia/Kolkata","policy":{"values":PolicyValues(**(rules or {})).model_dump(mode="json")},
            "definition":{"validity_days":30,"eligible_branch_ids":["A"],"discount_percent":"10"}})
    invoice=SimpleNamespace(id=uuid4(),paid_amount=Decimal(paid),total_amount=Decimal("1000"),tax_amount=Decimal("0"),
        credited_amount=Decimal("0"),credited_tax_amount=Decimal("0"),transferred_amount=Decimal("0"))
    return account,invoice

def state(account,invoice,stamp=None,**changes):
    return project_state(account,invoice,stamp or datetime(2026,12,3,tzinfo=timezone.utc),
        consumed_value=changes.pop("consumed_value",Decimal("0")),member_uses=changes.pop("member_uses",0),
        pauses=changes.pop("pauses",[]),resume_dates=changes.pop("resume_dates",{}),**changes)

@pytest.mark.parametrize("kind,paid,rule,status",[
    ("MEMBERSHIP","500",{},"PAYMENT_HOLD"),
    ("MEMBERSHIP","500",{"membership_full_payment_required":False},"ACTIVE"),
    ("MEMBERSHIP","0",{"membership_full_payment_required":False},"PAYMENT_HOLD"),
    ("PACKAGE","500",{},"PAYMENT_HOLD"),
    ("PACKAGE","500",{"package_activation":"PAID_VALUE"},"ACTIVE"),
    ("PACKAGE","500",{"package_activation":"PART_PAYMENT_FULL_BENEFITS"},"ACTIVE"),
])
def test_funding_policies_remain_distinct(kind,paid,rule,status):
    account,invoice=contract(kind,paid,rule)
    assert state(account,invoice)["status"]==status

def test_paid_value_budget_does_not_make_remaining_debt_spendable():
    account,invoice=contract("PACKAGE","500",{"package_activation":"PAID_VALUE"})
    result=state(account,invoice,consumed_value=Decimal("200"))
    assert result["redeemable_value"]==Decimal("300")

def test_expiry_uses_selling_branch_date_and_exclusive_end():
    account,invoice=contract(started=date(2026,12,1))
    assert state(account,invoice,datetime(2026,12,30,18,29,tzinfo=timezone.utc))["status"]=="ACTIVE"
    assert state(account,invoice,datetime(2026,12,30,18,30,tzinfo=timezone.utc))["status"]=="EXPIRED"

def test_credits_cannot_manufacture_full_payment_activation():
    account,invoice=contract(paid="500")
    invoice.credited_amount=Decimal("500")
    assert state(account,invoice)["status"]=="PAYMENT_HOLD"

def test_cancelled_contract_keeps_history_without_usable_value():
    account,invoice=contract("PACKAGE")
    account.status="CANCELLED"
    result=state(account,invoice)
    assert result["status"]=="CANCELLED" and result["redeemable_value"]==0

def test_pending_purchase_waits_for_activation_not_first_read():
    account,invoice=contract(started=None,paid="500")
    assert state(account,invoice)["status"]=="PENDING_PAYMENT"
    assert account.started_on is None

def test_pause_extends_only_actual_elapsed_interval():
    pauses=[{"id":"pause","starts_on":"2026-12-05","resumes_on":"2026-12-15"}]
    current=term_state(date(2026,12,1),30,date(2026,12,7),pauses,{},True)
    assert current["extension_days"]==2 and current["pause_days_used"]==10 and current["paused_until"]==date(2026,12,15)
    resumed=term_state(date(2026,12,1),30,date(2026,12,20),pauses,{"pause":date(2026,12,8)},True)
    assert resumed["extension_days"]==3 and resumed["pause_days_used"]==3 and resumed["paused_until"] is None
    assert resumed["expires_on"]==date(2027,1,3)

def test_pause_without_extension_does_not_extend_expiry():
    result=term_state(date(2026,12,1),30,date(2026,12,20),
        [{"id":"pause","starts_on":"2026-12-05","resumes_on":"2026-12-15"}],{},False)
    assert result["extension_days"]==0 and result["expires_on"]==date(2026,12,31)

@pytest.mark.parametrize("days",[0,366,True,1.5])
def test_pause_request_requires_bounded_whole_days(days):
    with pytest.raises(ValidationError):
        PauseIn(idempotency_key=uuid4(),expected_revision=1,reason="Reviewed pause",days=days)

def test_branch_exception_cannot_be_empty():
    with pytest.raises(ValidationError):
        BranchExceptionIn(idempotency_key=uuid4(),expected_revision=1,reason="Reviewed exception",eligible_branch_ids=[])

def test_cancellation_quote_changes_when_payment_or_business_date_changes():
    account,invoice=contract("PACKAGE",paid="500")
    first=cancellation_document(account,invoice,state(account,invoice))
    invoice.paid_amount=Decimal("600")
    second=cancellation_document(account,invoice,state(account,invoice))
    third=cancellation_document(account,invoice,state(account,invoice,datetime(2026,12,4,tzinfo=timezone.utc)))
    assert len(first["quote_hash"])==64 and len({first["quote_hash"],second["quote_hash"],third["quote_hash"]})==3
    assert Decimal(second["refund"])==600 and Decimal(second["balance_due_after"])==0

def test_duplicate_original_payment_returns_rejected():
    payment=uuid4()
    with pytest.raises(ValidationError):
        CancelIn(idempotency_key=uuid4(),expected_revision=1,reason="Reviewed cancellation",quote_hash="a"*64,
            returns=[{"payment_id":payment,"amount":"1"},{"payment_id":payment,"amount":"1"}])

def test_purchase_review_binds_both_hash_and_version():
    version=uuid4()
    request=BenefitPurchaseIn(plan_id=uuid4(),plan_version_id=version,quote_hash="a"*64)
    assert_reviewed_quote({"plan_version_id":str(version),"quote_hash":"a"*64},request)
    for changes in ({"quote_hash":"b"*64},{"plan_version_id":str(uuid4())}):
        with pytest.raises(HTTPException) as exc:
            assert_reviewed_quote({"plan_version_id":str(version),"quote_hash":"a"*64,**changes},request)
        assert exc.value.status_code==409

def test_purchase_bill_is_dedicated_and_requires_customer():
    args={"branch_id":uuid4(),"idempotency_key":uuid4(),
        "benefit_purchase":{"plan_id":uuid4(),"plan_version_id":uuid4(),"quote_hash":"a"*64}}
    with pytest.raises(ValidationError):InvoiceCreate(**args)
    args["customer_id"]=uuid4()
    InvoiceCreate(**args)
    for changes in ({"discount_type":"PERCENT","discount_value":"10"},
        {"lines":[{"branch_service_id":uuid4(),"quantity":1}]},
        {"product_lines":[{"product_id":uuid4(),"quantity":1}]},{"appointment_id":uuid4()}):
        with pytest.raises(ValidationError):InvoiceCreate(**{**args,**changes})

def test_new_purchase_field_preserves_legacy_invoice_intent():
    request=InvoiceCreate(branch_id=uuid4(),idempotency_key=uuid4(),lines=[{"branch_service_id":uuid4(),"quantity":1}])
    document=request.model_dump(mode="python")
    assert "benefit_purchase" not in document
    expected=sha256(json.dumps(["INVOICE_CREATED",str(request.branch_id),canonical_value(document)],
        sort_keys=True,separators=(",",":")).encode()).hexdigest()
    assert fingerprint("INVOICE_CREATED",request.branch_id,request)==expected

@pytest.mark.asyncio
async def test_activation_occurs_once_after_full_payment_in_original_timezone():
    account,invoice=contract(started=None,paid="500")
    session=AsyncMock();session.add=MagicMock()
    current=SimpleNamespace(user_id=uuid4())
    stamp=datetime(2026,12,4,20,0,tzinfo=timezone.utc)
    await activate_if_funded(session,current,account,invoice,stamp)
    assert account.started_on is None
    session.add.assert_not_called()
    invoice.paid_amount=Decimal("1000")
    await activate_if_funded(session,current,account,invoice,stamp)
    assert account.started_on==date(2026,12,5) and account.revision==2
    await activate_if_funded(session,current,account,invoice,stamp)
    assert session.add.call_count==1

def test_plan_snapshot_is_revalidated_without_republishing_derived_fields():
    original={"kind":"PACKAGE","name":"Three visits","currency_code":"INR","price":"1000","validity_days":90,
        "eligible_branch_ids":[str(uuid4())],"components":[{"service_id":str(uuid4()),"quantity":3,
        "allocated_value":"1000","service_name":"Haircut","service_code":"CUT"}],"schema_version":1,"service_scope":"PACKAGE_COMPONENTS"}
    before=deepcopy(original)
    result=validated_plan(original)
    assert result.components[0].quantity==3 and original==before
