from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from app.modules.membership.schemas.plans import PlanDefinitionIn, PlanCreateIn, PlanPublishIn, PlanStatusIn
from app.modules.membership.api import plans as api

def definition(**changes):
    return {"kind":"MEMBERSHIP","name":"Service savings","currency_code":"INR","validity_days":90,
        "price":"1000.00","discount_percent":"10","eligible_branch_ids":[str(uuid4())],**changes}

@pytest.mark.parametrize("changes",[
    {"discount_percent":"0"},{"discount_percent":"100.01"},{"price":"NaN"},{"price":"Infinity"},
    {"price":"1.001"},{"validity_days":True},{"validity_days":0},{"eligible_branch_ids":[]},
    {"currency_code":"inr"},{"name":"  "},{"unknown":"value"},
    {"components":[{"service_id":str(uuid4()),"quantity":1,"allocated_value":"1000"}]},
])
def test_membership_terms_reject_invalid_input(changes):
    with pytest.raises(ValidationError):PlanDefinitionIn(**definition(**changes))

def test_package_allocation_supports_indivisible_per_visit_prices():
    parsed=PlanDefinitionIn(**definition(kind="PACKAGE",discount_percent="0",
        components=[{"service_id":str(uuid4()),"quantity":3,"allocated_value":"1000"}]))
    assert parsed.components[0].allocated_value==Decimal("1000") and parsed.components[0].quantity==3

@pytest.mark.parametrize("components,price",[
    ([], "0"),
    ([{"service_id":str(uuid4()),"quantity":True,"allocated_value":"1000"}],"1000"),
    ([{"service_id":str(uuid4()),"quantity":0,"allocated_value":"1000"}],"1000"),
    ([{"service_id":str(uuid4()),"quantity":1,"allocated_value":"999"}],"1000"),
    ([{"service_id":str(uuid4()),"quantity":1,"allocated_value":"1000.001"}],"1000"),
])
def test_package_quantities_and_allocations_must_reconcile(components,price):
    with pytest.raises(ValidationError):PlanDefinitionIn(**definition(kind="PACKAGE",discount_percent="0",price=price,components=components))

def test_duplicate_branches_and_services_rejected():
    branch=str(uuid4());service=str(uuid4())
    with pytest.raises(ValidationError):PlanDefinitionIn(**definition(eligible_branch_ids=[branch,branch]))
    with pytest.raises(ValidationError):
        PlanDefinitionIn(**definition(kind="PACKAGE",discount_percent="0",components=[
            {"service_id":service,"quantity":1,"allocated_value":"500"},
            {"service_id":service,"quantity":1,"allocated_value":"500"}]))

@pytest.mark.parametrize("reason",["","  ","ab"])
def test_changes_require_meaningful_reason(reason):
    with pytest.raises(ValidationError):PlanCreateIn(code="SAVE",definition=definition(),reason=reason)

@pytest.mark.asyncio
async def test_branch_plan_manage_is_not_organization_definition_authority(monkeypatch):
    auth=SimpleNamespace(has_permission=AsyncMock(return_value=False))
    monkeypatch.setattr(api,"AuthorizationService",lambda session:auth)
    with pytest.raises(HTTPException) as error:
        await api.authorize_plan(AsyncMock(),SimpleNamespace(organization_id=uuid4(),user_id=uuid4()),write=True,branch_id=uuid4())
    assert error.value.status_code==403
    assert all("branch_id" not in call.kwargs for call in auth.has_permission.await_args_list)

@pytest.mark.asyncio
@pytest.mark.parametrize("failure",["stale","kind","foreign"])
async def test_invalid_publication_cannot_write_or_commit(monkeypatch,failure):
    monkeypatch.setattr(api,"authorize_plan",AsyncMock())
    monkeypatch.setattr(api,"normalized_definition",AsyncMock())
    plan=SimpleNamespace(revision=2,kind="PACKAGE" if failure=="kind" else "MEMBERSHIP")
    session=AsyncMock();session.add=MagicMock();session.scalar.return_value=None if failure=="foreign" else plan
    request=PlanPublishIn(expected_revision=1 if failure=="stale" else 2,definition=definition(),reason="Publish revised terms")
    with pytest.raises(HTTPException):
        await api.publish_plan(uuid4(),request,SimpleNamespace(organization_id=uuid4(),user_id=uuid4()),session)
    session.add.assert_not_called();session.commit.assert_not_awaited()
    api.normalized_definition.assert_not_awaited()

@pytest.mark.asyncio
async def test_selected_branch_must_match_currency_and_organization(monkeypatch):
    session=AsyncMock();session.scalars.return_value=MagicMock(all=lambda:[])
    with pytest.raises(HTTPException) as error:
        await api.normalized_definition(session,SimpleNamespace(organization_id=uuid4()),PlanDefinitionIn(**definition()))
    assert error.value.status_code==422

@pytest.mark.asyncio
async def test_noop_status_still_validates_actor_and_revision(monkeypatch):
    authorized=AsyncMock()
    monkeypatch.setattr(api,"authorize_plan",authorized)
    session=AsyncMock();session.add=MagicMock();session.scalar.return_value=SimpleNamespace(revision=3,status="ACTIVE")
    with pytest.raises(HTTPException) as error:
        await api.plan_status(uuid4(),PlanStatusIn(expected_revision=2,status="ACTIVE",reason="Review current status"),
            SimpleNamespace(organization_id=uuid4(),user_id=uuid4()),session)
    assert error.value.status_code==409
    authorized.assert_awaited();session.commit.assert_not_awaited()
