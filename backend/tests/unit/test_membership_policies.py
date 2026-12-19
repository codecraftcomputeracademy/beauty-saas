from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from app.modules.membership.services.policies import (
    CATALOG, POLICY_KEYS, PolicyValues, next_grants, resolve_policy, purchase_policy_snapshot,
)
from app.modules.membership.api.policies import PolicyWrite, save_policy
from app.modules.membership.services import policies
from app.modules.membership.api import policies as api

def row(values=None, grants=None, revision=1):
    return SimpleNamespace(values=values or {}, override_grants=grants or {}, revision=revision)

def test_catalog_covers_validated_defaults_and_safe_activation():
    defaults, overrides, suppressed = resolve_policy(None)
    assert {item["key"] for item in CATALOG} == POLICY_KEYS == set(defaults)
    assert defaults["membership_full_payment_required"] is True
    assert defaults["package_activation"] == "FULL_PAYMENT"
    assert defaults["discount_stacking"] == "NONE"
    assert overrides == {} and suppressed == []

@pytest.mark.parametrize("values", [
    {"package_activation":"ANYTHING"}, {"discount_stacking":"ALL"},
    {"membership_full_payment_required":"false"}, {"package_pause_allowed":1},
    {"membership_pause_days_limit":0}, {"package_pause_days_limit":366},
    {"membership_pause_days_limit":True}, {"membership_pause_days_limit":1.5},
    {"package_cancellation_fee_percent":"100.01"}, {"membership_cancellation_fee_percent":"-0.01"},
    {"package_cancellation_fee_percent":"NaN"}, {"membership_cancellation_fee_percent":"Infinity"},
    {"membership_cancellation_fee_percent":"1.234"}, {"unknown_policy":True},
])
def test_invalid_financial_policy_rejected(values):
    with pytest.raises(ValidationError):
        PolicyValues(**values)

def test_only_explicitly_delegated_branch_values_apply():
    org = row({"package_activation":"FULL_PAYMENT"}, {"package_activation":2})
    branch = row({"package_activation":"PAID_VALUE", "membership_full_payment_required":False},
                 {"package_activation":2,"membership_full_payment_required":1})
    values, active, suppressed = resolve_policy(org,branch)
    assert values["package_activation"] == "PAID_VALUE"
    assert values["membership_full_payment_required"] is True
    assert active == {"package_activation":"PAID_VALUE"}
    assert suppressed == ["membership_full_payment_required"]

def test_revoking_and_regranting_permission_cannot_revive_old_override():
    key = "discount_stacking"
    branch = row({key:"AFTER_OTHER_DISCOUNTS"},{key:1})
    assert resolve_policy(row(grants={key:1}),branch)[0][key] == "AFTER_OTHER_DISCOUNTS"
    revoked = next_grants({key:1},[],2)
    assert resolve_policy(row(grants=revoked),branch)[0][key] == "NONE"
    regranted = next_grants(revoked,[key],3)
    assert resolve_policy(row(grants=regranted),branch)[0][key] == "NONE"
    renewed = row({key:"AFTER_OTHER_DISCOUNTS"},regranted)
    assert resolve_policy(row(grants=regranted),renewed)[0][key] == "AFTER_OTHER_DISCOUNTS"

def test_unrelated_default_change_preserves_authorized_override():
    key = "package_pause_allowed"
    grants = next_grants({key:1},[key,"discount_stacking"],5)
    assert grants[key] == 1 and grants["discount_stacking"] == 5
    assert resolve_policy(row({"package_activation":"PAID_VALUE"},grants),row({key:True},{key:1}))[0][key] is True

def test_unknown_override_authority_cannot_be_granted():
    with pytest.raises(HTTPException) as exc:
        next_grants({},["allow_cross_currency"],1)
    assert exc.value.status_code == 422

@pytest.mark.asyncio
async def test_purchase_snapshot_is_detached_from_future_policy_edits(monkeypatch):
    original = row({"package_activation":"PAID_VALUE"},revision=4)
    branch = row({"discount_stacking":"AFTER_OTHER_DISCOUNTS"},{"discount_stacking":1},2)
    monkeypatch.setattr(policies,"lock_policies",AsyncMock())
    monkeypatch.setattr(policies,"latest_policy",AsyncMock(side_effect=[original,branch]))
    snapshot = await purchase_policy_snapshot(AsyncMock(),uuid4(),uuid4())
    original.values["package_activation"] = "FULL_PAYMENT"
    assert snapshot["values"]["package_activation"] == "PAID_VALUE"
    assert snapshot["organization_revision"] == 4 and snapshot["branch_revision"] == 2
    policies.lock_policies.assert_awaited_once()
    assert policies.lock_policies.await_args.kwargs["shared"] is True

@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["stale_org","stale_branch","locked","authority","invalid_value"])
async def test_invalid_branch_writes_never_add_policy_or_audit(monkeypatch,failure):
    org = row(grants={"package_pause_allowed":2},revision=2)
    branch = row(revision=1)
    monkeypatch.setattr(api,"authorize",AsyncMock())
    monkeypatch.setattr(api,"lock_policies",AsyncMock())
    monkeypatch.setattr(api,"latest_policy",AsyncMock(side_effect=[org,branch]))
    db = AsyncMock();db.add=MagicMock()
    args = {"expected_revision":1,"expected_organization_revision":2,"reason":"Reviewed branch policy",
            "values":{"package_pause_allowed":True}}
    if failure=="stale_org":args["expected_organization_revision"]=1
    if failure=="stale_branch":args["expected_revision"]=0
    if failure=="locked":args["values"]={"membership_full_payment_required":False}
    if failure=="authority":args["overridable_keys"]=[]
    if failure=="invalid_value":args["values"]={"package_pause_allowed":"no"}
    with pytest.raises(HTTPException):
        await save_policy(PolicyWrite(**args),uuid4(),SimpleNamespace(organization_id=uuid4(),user_id=uuid4()),db)
    db.add.assert_not_called()
    db.commit.assert_not_awaited()

@pytest.mark.parametrize("reason",["", "   ", "ab"])
def test_policy_change_requires_meaningful_reason(reason):
    with pytest.raises(ValidationError):
        PolicyWrite(expected_revision=0,expected_organization_revision=0,values={},reason=reason)

@pytest.mark.asyncio
async def test_branch_can_remove_all_its_overrides(monkeypatch):
    org = row(grants={"package_pause_allowed":2},revision=2)
    branch = row({"package_pause_allowed":True},{"package_pause_allowed":2},revision=1)
    monkeypatch.setattr(api,"authorize",AsyncMock())
    monkeypatch.setattr(api,"lock_policies",AsyncMock())
    monkeypatch.setattr(api,"latest_policy",AsyncMock(side_effect=[org,branch]))
    db=AsyncMock();db.add=MagicMock()
    result=await save_policy(PolicyWrite(expected_revision=1,expected_organization_revision=2,values={},reason="Return to organization defaults"),
                            uuid4(),SimpleNamespace(organization_id=uuid4(),user_id=uuid4()),db)
    assert result["overrides"] == {}
    assert result["values"]["package_pause_allowed"] is False
    assert db.add.call_count == 2
    db.commit.assert_awaited_once()
