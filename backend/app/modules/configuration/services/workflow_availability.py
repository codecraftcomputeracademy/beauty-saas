"""Configuration gates for the shipped optional retail, inventory and compensation workflows."""
from fastapi import HTTPException

from app.modules.configuration.services.effective_availability_service import EffectiveAvailabilityService


def capability_for_action(code):
    if code == "MEMBERSHIP_SELL":
        return "MEMBERSHIPS_PACKAGES"
    if code.startswith("PRODUCT_"):
        return "RETAIL_PRODUCTS"
    if code.startswith(("INVENTORY_", "PURCHASE_ORDER_", "SUPPLIER_")):
        return "INVENTORY_MANAGEMENT"
    if code.startswith("EMPLOYEE_COMPENSATION_"):
        return "STAFF_INCENTIVES"
    return None


async def workflow_enabled(session, organization_id, action, branch_id=None):
    key = capability_for_action(action)
    if key is None:
        return True
    state = await EffectiveAvailabilityService(session).resolve(
        organization_id=organization_id, capability_key=key, branch_id=branch_id,
    )
    return state.available


async def require_workflow_enabled(session, organization_id, action, branch_id=None):
    if not await workflow_enabled(session, organization_id, action, branch_id):
        raise HTTPException(403, "This feature is unavailable in the selected organization or branch.")
