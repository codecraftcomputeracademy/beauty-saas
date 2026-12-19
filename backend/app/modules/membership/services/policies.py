"""Typed organization defaults and explicitly delegated branch overrides.

These values are purchase inputs, never a live reference for already sold terms.
Override grant generations prevent revoked values from silently returning.
"""
from decimal import Decimal
from hashlib import sha256
from typing import Literal
from uuid import UUID
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from sqlalchemy import func, select
from app.modules.membership.models import MembershipPolicyVersion

class PolicyValues(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_default=True)
    membership_full_payment_required: StrictBool = True
    package_activation: Literal["FULL_PAYMENT", "PAID_VALUE", "PART_PAYMENT_FULL_BENEFITS"] = "FULL_PAYMENT"
    discount_stacking: Literal["NONE", "AFTER_OTHER_DISCOUNTS"] = "NONE"
    member_branch_override_allowed: StrictBool = True
    package_refund: Literal["NONE", "UNUSED_VALUE", "UNUSED_LESS_FEE"] = "UNUSED_VALUE"
    membership_refund: Literal["NONE", "BEFORE_FIRST_USE", "REMAINING_DAYS"] = "BEFORE_FIRST_USE"
    package_cancellation_fee_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100, max_digits=5, decimal_places=2)
    membership_cancellation_fee_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100, max_digits=5, decimal_places=2)
    membership_pause_allowed: StrictBool = False
    package_pause_allowed: StrictBool = False
    membership_pause_days_limit: StrictInt = Field(default=30, ge=1, le=365)
    package_pause_days_limit: StrictInt = Field(default=30, ge=1, le=365)
    pause_extends_expiry: StrictBool = True


# Labels/options are supplied by the API so UI and enforcement share one vocabulary.
CATALOG = [
    {"key": "member_branch_override_allowed", "category": "Eligibility & branch access", "label": "Allow individual member branch exceptions", "type": "boolean", "help": "Authorized administrators may change eligible branches for a member, with a reason. Same-currency access remains mandatory."},
    {"key": "membership_full_payment_required", "category": "Payments & activation", "label": "Require full membership payment", "type": "boolean", "help": "When disabled, a positive partial payment can activate membership benefits; remaining debt is retained."},
    {"key": "package_activation", "category": "Payments & activation", "label": "Package activation", "type": "select", "options": [
        {"value": "FULL_PAYMENT", "label": "After full payment"},
        {"value": "PAID_VALUE", "label": "Partial payment: use only paid value"},
        {"value": "PART_PAYMENT_FULL_BENEFITS", "label": "Partial payment: full benefits with an outstanding balance"}],
        "help": "Paid-value usage is capped by net funds received. Full benefits on partial payment permits an outstanding balance."},
    {"key": "discount_stacking", "category": "Redemption & discounts", "label": "Combine membership and other discounts", "type": "select", "options": [
        {"value": "NONE", "label": "Do not combine"},
        {"value": "AFTER_OTHER_DISCOUNTS", "label": "Apply membership percentage after other discounts"}],
        "help": "The plan percentage covers all services. It does not discount retail products or prior debt."},
    {"key": "package_refund", "category": "Cancellation & refunds", "label": "Package refund policy", "type": "select", "options": [
        {"value": "NONE", "label": "No refund"}, {"value": "UNUSED_VALUE", "label": "Unused purchased value"},
        {"value": "UNUSED_LESS_FEE", "label": "Unused purchased value less a cancellation fee"}], "help": "Original package allocation determines unused value; refunds cannot exceed eligible net funding."},
    {"key": "package_cancellation_fee_percent", "category": "Cancellation & refunds", "label": "Package cancellation fee (%)", "type": "number", "min": 0, "max": 100, "step": "0.01", "help": "Percentage of eligible unused value; applies only to the fee-based package refund policy."},
    {"key": "membership_refund", "category": "Cancellation & refunds", "label": "Membership refund policy", "type": "select", "options": [
        {"value": "NONE", "label": "No refund"}, {"value": "BEFORE_FIRST_USE", "label": "Before first benefit use"},
        {"value": "REMAINING_DAYS", "label": "Prorate remaining membership days"}], "help": "Refunds retain original payment and purchase terms."},
    {"key": "membership_cancellation_fee_percent", "category": "Cancellation & refunds", "label": "Membership cancellation fee (%)", "type": "number", "min": 0, "max": 100, "step": "0.01", "help": "Percentage deducted from the eligible membership refund; ignored for a no-refund policy."},
    {"key": "membership_pause_allowed", "category": "Pauses & validity", "label": "Allow membership pauses", "type": "boolean", "help": "A paused membership cannot supply discounts."},
    {"key": "membership_pause_days_limit", "category": "Pauses & validity", "label": "Membership pause allowance (days)", "type": "number", "min": 1, "max": 365, "step": "1", "help": "Maximum cumulative pause days during one purchased term."},
    {"key": "package_pause_allowed", "category": "Pauses & validity", "label": "Allow package pauses", "type": "boolean", "help": "A paused package cannot be redeemed."},
    {"key": "package_pause_days_limit", "category": "Pauses & validity", "label": "Package pause allowance (days)", "type": "number", "min": 1, "max": 365, "step": "1", "help": "Maximum cumulative pause days during one purchased term."},
    {"key": "pause_extends_expiry", "category": "Pauses & validity", "label": "Extend expiry by eligible paused days", "type": "boolean", "help": "Extension is capped by the purchased pause allowance."},
]
INVARIANTS = [
    "Each membership plan sets a percentage covering all services.",
    "Plan administrators select eligible branches; cross-branch use requires the purchase currency.",
    "Renewals are manual purchases under the terms in effect at renewal.",
    "Existing purchases retain their original policy and plan terms.",
    "Collections belong to the selling branch; redeemed service value belongs to the serving branch.",
    "Administrative exceptions and policy changes retain actor, reason and history.",
]
POLICY_KEYS = frozenset(PolicyValues.model_fields)


def organization_values(row):
    return PolicyValues.model_validate(row.values if row else {}).model_dump(mode="json")


def next_grants(previous, allowed, revision):
    unknown = set(allowed) - POLICY_KEYS
    if unknown:
        raise HTTPException(422, "Unknown branch-override setting: " + ", ".join(sorted(unknown)))
    # The epoch changes only when permission is newly granted.
    return {key: previous.get(key, revision) for key in sorted(set(allowed))}


def resolve_policy(organization, branch=None):
    values = organization_values(organization)
    grants = organization.override_grants if organization else {}
    active, suppressed = {}, []
    if branch:
        for key, value in branch.values.items():
            if key in POLICY_KEYS and key in grants and branch.override_grants.get(key) == grants[key]:
                active[key] = value
            else:
                suppressed.append(key)
    values.update(active)
    values = PolicyValues.model_validate(values).model_dump(mode="json")
    return values, active, sorted(suppressed)


async def lock_policies(session, organization_id, *, shared=False):
    key = int.from_bytes(sha256(f"membership-policy:{organization_id}".encode()).digest()[:8], "big", signed=True)
    lock = func.pg_advisory_xact_lock_shared if shared else func.pg_advisory_xact_lock
    await session.execute(select(lock(key)))


async def latest_policy(session, organization_id: UUID, branch_id: UUID | None = None):
    return await session.scalar(select(MembershipPolicyVersion).where(
        MembershipPolicyVersion.organization_id == organization_id,
        MembershipPolicyVersion.branch_id == branch_id,
    ).order_by(MembershipPolicyVersion.revision.desc()).limit(1))


async def purchase_policy_snapshot(session, organization_id, branch_id):
    """Caller owns commit; hold a shared lock through purchase persistence."""
    await lock_policies(session, organization_id, shared=True)
    organization = await latest_policy(session, organization_id)
    branch = await latest_policy(session, organization_id, branch_id)
    values, _, _ = resolve_policy(organization, branch)
    return {"schema_version": 1, "organization_revision": organization.revision if organization else 0,
            "branch_revision": branch.revision if branch else 0, "values": values}
