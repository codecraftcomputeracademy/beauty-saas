"""Serialize funded benefit consumption with its service invoice."""
from decimal import Decimal
from uuid import UUID, uuid4
from fastapi import HTTPException
from sqlalchemy import select
from app.modules.authorization.branch_permissions import ensure_branch_permission
from app.modules.billing.models import Invoice, InvoiceLine
from app.modules.customer.models.customer import Customer
from app.modules.billing.services.invoice_calculations import calculate_discount, calculate_invoice_totals
from app.modules.membership.models.account import BenefitAccount, BenefitEvent
from app.modules.membership.services.contract_state import account_state
from app.modules.membership.services.benefit_calculations import allocate_money, consume_allocation, membership_discount
from app.modules.membership.services.purchases import event

ZERO = Decimal("0.00")

async def prepare_redemption(session, current, request, branch, stamp):
    ids = {line.package_account_id for line in request.lines if line.package_account_id}
    if request.membership_account_id:
        ids.add(request.membership_account_id)
    if not ids:
        return None
    if request.customer_id is None:
        raise HTTPException(422, "Select the benefit owner before applying a membership or package")
    customer = await session.scalar(select(Customer).where(Customer.organization_id == current.organization_id,
        Customer.id == request.customer_id, Customer.status == "ACTIVE").with_for_update(read=True, key_share=True))
    if customer is None:
        raise HTTPException(422, "Select an active customer before using benefits")
    await ensure_branch_permission(session, current, "MEMBERSHIP_REDEEM", request.branch_id)
    accounts = (await session.scalars(select(BenefitAccount).where(
        BenefitAccount.organization_id == current.organization_id, BenefitAccount.customer_id == request.customer_id,
        BenefitAccount.id.in_(ids),
    ).order_by(BenefitAccount.id).with_for_update().execution_options(populate_existing=True))).all()
    if {account.id for account in accounts} != ids:
        raise HTTPException(422, "Selected benefits do not belong to this customer")
    invoices = (await session.scalars(select(Invoice).where(
        Invoice.organization_id == current.organization_id,
        Invoice.id.in_([account.purchase_invoice_id for account in accounts]),
    ).order_by(Invoice.id).with_for_update().execution_options(populate_existing=True))).all()
    by_invoice = {invoice.id: invoice for invoice in invoices}
    state = {}
    for account in accounts:
        value = await account_state(session, account, by_invoice[account.purchase_invoice_id], stamp)
        if value["status"] != "ACTIVE":
            raise HTTPException(409, f"{account.terms['definition']['name']} is {value['status'].lower().replace('_', ' ')}")
        if str(branch.id) not in value["eligible_branch_ids"] or account.currency_code != branch.currency_code:
            raise HTTPException(422, "This benefit is not eligible at this branch and currency")
        state[account.id] = value
    by_id = {account.id: account for account in accounts}
    if request.membership_account_id and by_id[request.membership_account_id].kind != "MEMBERSHIP":
        raise HTTPException(422, "Select a membership for the service discount")
    if any(by_id[line.package_account_id].kind != "PACKAGE" for line in request.lines if line.package_account_id):
        raise HTTPException(422, "Select a prepaid package for service quantities")
    return {"accounts": by_id, "state": state, "uses": [], "member_id": request.membership_account_id, "member_discount": ZERO}

def consume_package(context, line, service_id, unit_price):
    if not line.package_account_id:
        return ZERO, None
    account_id = line.package_account_id
    value = context["state"][account_id]
    remaining = value["components"].get(str(service_id))
    quantity = line.package_quantity
    if remaining is None or quantity > remaining["quantity"]:
        raise HTTPException(409, "The package has insufficient remaining visits for this service")
    net, remaining_net = consume_allocation(remaining["net_value"], remaining["quantity"], quantity)
    tax, remaining_tax = consume_allocation(remaining["tax_value"], remaining["quantity"], quantity)
    if net + tax > value["redeemable_value"]:
        raise HTTPException(409, "Collect more of the original package balance before using these visits")
    remaining.update(quantity=remaining["quantity"] - quantity, net_value=remaining_net, tax_value=remaining_tax)
    value["redeemable_value"] -= net + tax
    line_id = uuid4()
    context["uses"].append({"account_id": account_id, "line_id": line_id, "service_id": service_id,
        "quantity": quantity, "net_value": net, "tax_value": tax})
    return (unit_price * quantity).quantize(Decimal("0.01")), line_id

def benefit_totals(context, lines, subtotal, prepaid, ordinary_discounts, discount_type, discount_value, tax_rate):
    bill_discount = calculate_discount(subtotal - prepaid - ordinary_discounts, discount_type, discount_value)
    member_total = ZERO
    if context and context["member_id"]:
        account = context["accounts"][context["member_id"]]
        rules = context["state"][account.id]["rules"]
        allocated = allocate_money(bill_discount, [row["line_total"] for row in lines])
        for row, share in zip(lines, allocated):
            if not row.get("branch_service_id"):
                continue
            gross = row["unit_price"] * row["quantity"] - row.get("prepaid_amount", ZERO)
            benefit = membership_discount(gross, row["discount_amount"] + share,
                Decimal(account.terms["definition"]["discount_percent"]), rules.discount_stacking)
            if benefit:
                row["membership_account_id"] = account.id
                row["benefit_discount_amount"] = benefit
                row["discount_amount"] += benefit
                row["line_total"] -= benefit
                member_total += benefit
        context["member_discount"] = member_total
    # Keep the reviewed ordinary bill discount fixed; membership follows it.
    _, total_discount, tax, total = calculate_invoice_totals(
        subtotal - prepaid, ordinary_discounts + member_total, "FIXED", bill_discount, tax_rate)
    return bill_discount, total_discount, tax, total

async def post_redemption(session, current, context, invoice, stamp):
    if not context:
        return
    touched = set()
    for usage in context["uses"]:
        account = context["accounts"][usage["account_id"]]
        session.add(event(account, current, "REDEEMED", "redeem:" + str(usage["line_id"]), stamp,
            branch_id=invoice.branch_id, invoice_id=invoice.id, invoice_line_id=usage["line_id"],
            service_id=usage["service_id"], quantity_delta=-usage["quantity"],
            net_value=usage["net_value"], tax_value=usage["tax_value"]))
        touched.add(account.id)
    if context["member_discount"]:
        account = context["accounts"][context["member_id"]]
        session.add(event(account, current, "MEMBERSHIP_USED", "membership:" + str(invoice.id), stamp,
            branch_id=invoice.branch_id, invoice_id=invoice.id, net_value=context["member_discount"]))
        touched.add(account.id)
    for account_id in touched:
        context["accounts"][account_id].revision += 1

async def lock_invoice_benefits(session, organization_id, invoice_id):
    purchased = select(BenefitAccount.id).where(BenefitAccount.organization_id == organization_id,
        BenefitAccount.purchase_invoice_id == invoice_id)
    lines = (await session.execute(select(InvoiceLine.package_account_id, InvoiceLine.membership_account_id).where(
        InvoiceLine.organization_id == organization_id, InvoiceLine.invoice_id == invoice_id))).all()
    ids = {value for row in lines for value in row if value is not None}
    ids.update(await session.scalars(purchased))
    if not ids:
        return []
    return (await session.scalars(select(BenefitAccount).where(
        BenefitAccount.organization_id == organization_id, BenefitAccount.id.in_(ids),
    ).order_by(BenefitAccount.id).with_for_update().execution_options(populate_existing=True))).all()


async def restore_invoice_benefits(session, current, invoice, stamp, reason):
    """Restore original units only after the service charge is fully corrected."""
    await ensure_branch_permission(session, current, "MEMBERSHIP_CANCEL", invoice.branch_id)
    if invoice.transferred_amount or invoice.balance_carried_amount or invoice.credited_amount != invoice.total_amount:
        raise HTTPException(422, "Restore benefits only after the complete service invoice has been corrected")
    accounts = await lock_invoice_benefits(session, current.organization_id, invoice.id)
    by_id = {account.id: account for account in accounts}
    sources = (await session.scalars(select(BenefitEvent).where(
        BenefitEvent.organization_id == current.organization_id, BenefitEvent.invoice_id == invoice.id,
        BenefitEvent.event_type.in_(["REDEEMED", "MEMBERSHIP_USED"]),
    ).order_by(BenefitEvent.id))).all()
    if not sources:
        raise HTTPException(422, "This bill has no membership or package benefits to restore")
    restored = set(await session.scalars(select(BenefitEvent.source_event_id).where(
        BenefitEvent.organization_id == current.organization_id,
        BenefitEvent.source_event_id.in_([row.id for row in sources]),
        BenefitEvent.event_type.in_(["RESTORED", "MEMBERSHIP_REVERSED"]))))
    if restored:
        raise HTTPException(409, "Benefits from this bill have already been restored")
    if any(by_id[row.account_id].status != "OPEN" for row in sources):
        raise HTTPException(409, "A referenced benefit contract is cancelled; its original usage must remain retained")
    for row in sources:
        account = by_id[row.account_id]
        kind = "RESTORED" if row.event_type == "REDEEMED" else "MEMBERSHIP_REVERSED"
        session.add(event(account, current, kind, "restore:" + str(row.id), stamp,
            branch_id=invoice.branch_id, invoice_id=invoice.id, invoice_line_id=row.invoice_line_id,
            service_id=row.service_id, source_event_id=row.id, quantity_delta=-row.quantity_delta,
            net_value=row.net_value, tax_value=row.tax_value, reason=reason))
    for account_id in {row.account_id for row in sources}:
        by_id[account_id].revision += 1
    return len(sources)
