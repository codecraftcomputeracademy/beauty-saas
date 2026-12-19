"""Prepare exact purchased terms inside the existing invoice transaction.

No function in this module commits. The invoice's durable command owns both the
financial evidence and the customer's frozen benefit contract.
"""
from copy import deepcopy
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from pydantic import RootModel
from sqlalchemy import select
from app.core.command_intent import fingerprint
from app.core.request_context import request_correlation
from app.modules.authorization.branch_permissions import ensure_branch_permission
from app.modules.billing.models import Invoice
from app.modules.billing.services.business_day import billing_settings
from app.modules.billing.services.invoice_calculations import calculate_invoice_totals
from app.modules.customer.models.customer import Customer
from app.modules.organization.models.branch import Branch
from app.modules.membership.models.plan import BenefitPlan, BenefitPlanVersion
from app.modules.membership.models.account import BenefitAccount, BenefitEvent
from app.modules.membership.schemas.plans import PlanDefinitionIn, PackageComponentIn
from app.modules.membership.services.plan_definitions import normalized_definition
from app.modules.membership.services.policies import PolicyValues, purchase_policy_snapshot
from app.modules.membership.services.benefit_calculations import allocate_money, membership_is_funded, package_funding

ZERO = Decimal("0.00")

def validated_plan(definition):
    values = {key: definition[key] for key in PlanDefinitionIn.model_fields if key in definition}
    values["components"] = [
        {key: item[key] for key in PackageComponentIn.model_fields if key in item}
        for item in definition.get("components", [])
    ]
    return PlanDefinitionIn.model_validate(values)

async def quote_purchase(session, current, branch_id, customer_id, plan_id):
    await ensure_branch_permission(session, current, "MEMBERSHIP_SELL", branch_id)
    await ensure_branch_permission(session, current, "BILLING_CREATE", branch_id)
    customer = await session.scalar(select(Customer).where(
        Customer.organization_id == current.organization_id, Customer.id == customer_id,
        Customer.status == "ACTIVE", Customer.merged_into_customer_id.is_(None),
    ).with_for_update(read=True, key_share=True))
    if customer is None:
        raise HTTPException(422, "Choose an active customer before purchasing a plan")
    plan = await session.scalar(select(BenefitPlan).where(
        BenefitPlan.organization_id == current.organization_id, BenefitPlan.id == plan_id,
    ).with_for_update(read=True).execution_options(populate_existing=True))
    if plan is None or plan.status != "ACTIVE":
        raise HTTPException(409, "This plan is unavailable for new purchases")
    version = await session.scalar(select(BenefitPlanVersion).where(
        BenefitPlanVersion.organization_id == current.organization_id, BenefitPlanVersion.plan_id == plan.id,
    ).order_by(BenefitPlanVersion.revision.desc()).limit(1))
    definition = await normalized_definition(session, current, validated_plan(version.definition))
    branch = await session.scalar(select(Branch).where(
        Branch.organization_id == current.organization_id, Branch.id == branch_id, Branch.status == "ACTIVE",
    ).with_for_update(read=True).execution_options(populate_existing=True))
    if branch is None or str(branch.id) not in definition["eligible_branch_ids"] or branch.currency_code != definition["currency_code"]:
        raise HTTPException(422, "Choose a plan eligible at this branch and in its currency")
    policy = await purchase_policy_snapshot(session, current.organization_id, branch_id)
    if policy["organization_revision"] == 0:
        raise HTTPException(409, "An organization administrator must save membership and package policies before selling a plan")
    billing = await billing_settings(session, current.organization_id, branch_id)
    price = Decimal(definition["price"])
    _, _, tax, total = calculate_invoice_totals(price, ZERO, "NONE", ZERO, Decimal(billing["default_tax_rate_percent"]))
    document = {
        "schema_version": 1, "organization_id": str(current.organization_id),
        "branch_id": str(branch_id), "customer_id": str(customer_id),
        "plan_id": str(plan.id), "plan_code": plan.code, "plan_revision": plan.revision,
        "plan_version_id": str(version.id), "definition": definition, "policy": policy,
        "billing_policy": billing, "selling_timezone": branch.timezone or "UTC",
        "currency_code": branch.currency_code, "subtotal": str(price), "tax_amount": str(tax),
        "total_amount": str(total),
    }
    document["quote_hash"] = fingerprint("BENEFIT_PURCHASE_QUOTE", plan.id, RootModel[dict](document))
    return document

def assert_reviewed_quote(quoted, requested):
    if quoted["quote_hash"] != requested.quote_hash or quoted["plan_version_id"] != str(requested.plan_version_id):
        raise HTTPException(409, "Plan, policy or billing terms changed. Refresh and review the purchase quote.")

def funded(account, invoice, consumed=ZERO):
    rules = PolicyValues.model_validate(account.terms["policy"]["values"])
    sale = Decimal(account.terms["total_amount"])
    # Dedicated cancellation owns credits. Ordinary credit must not manufacture activation.
    if account.status != "OPEN" or invoice.credited_amount or invoice.transferred_amount:
        return False
    if account.kind == "MEMBERSHIP":
        return membership_is_funded(sale, invoice.paid_amount, rules.membership_full_payment_required)
    return package_funding(sale, invoice.paid_amount, consumed, rules.package_activation)["active"]

def event(account, current, event_type, event_key, stamp, **values):
    details = {"request_id": request_correlation.get(), **values.pop("details", {})}
    return BenefitEvent(
        organization_id=account.organization_id, account_id=account.id,
        branch_id=values.pop("branch_id", account.selling_branch_id), event_type=event_type,
        event_key=event_key, actor_user_id=current.user_id, created_at=stamp, details=details, **values,
    )

async def activate_if_funded(session, current, account, invoice, stamp):
    if account.started_on is not None or not funded(account, invoice):
        return
    account.started_on = stamp.astimezone(ZoneInfo(account.terms["selling_timezone"])).date()
    account.revision += 1
    session.add(event(account, current, "ACTIVATED", "activated", stamp, invoice_id=invoice.id,
        details={"started_on": account.started_on.isoformat(), "account_revision": account.revision}))

async def persist_purchase(session, current, quoted, invoice, stamp):
    allocations = []
    components = quoted["definition"]["components"]
    taxes = allocate_money(invoice.tax_amount, [Decimal(item["allocated_value"]) for item in components]) if components else []
    for item, tax in zip(components, taxes):
        allocations.append({"service_id": item["service_id"], "quantity": item["quantity"],
            "net_value": item["allocated_value"], "tax_value": str(tax)})
    terms = deepcopy(quoted)
    terms["allocations"] = allocations
    account = BenefitAccount(
        organization_id=current.organization_id, customer_id=invoice.customer_id,
        selling_branch_id=invoice.branch_id, purchase_invoice_id=invoice.id,
        plan_version_id=UUID(quoted["plan_version_id"]), kind=quoted["definition"]["kind"],
        currency_code=invoice.currency_code, status="OPEN", revision=1, terms=terms,
        created_by_user_id=current.user_id, created_at=stamp,
    )
    session.add(account)
    await session.flush()
    session.add(event(account, current, "PURCHASED", "purchased", stamp, invoice_id=invoice.id,
        details={"plan_version_id": quoted["plan_version_id"], "quote_hash": quoted["quote_hash"]}))
    for allocation in allocations:
        session.add(event(account, current, "GRANTED", "grant:" + allocation["service_id"], stamp,
            service_id=UUID(allocation["service_id"]), invoice_id=invoice.id,
            quantity_delta=allocation["quantity"], net_value=Decimal(allocation["net_value"]),
            tax_value=Decimal(allocation["tax_value"])))
    await activate_if_funded(session, current, account, invoice, stamp)
    await session.flush()
    return account

async def lock_purchase_account(session, organization_id, invoice_id):
    return await session.scalar(select(BenefitAccount).where(
        BenefitAccount.organization_id == organization_id, BenefitAccount.purchase_invoice_id == invoice_id,
    ).with_for_update().execution_options(populate_existing=True))
