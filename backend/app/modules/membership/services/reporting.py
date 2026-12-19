"""Operational prepaid allocation projections, separate from tender collections."""
from decimal import Decimal
from sqlalchemy import select, func, case
from app.modules.membership.models.account import BenefitAccount, BenefitEvent
from app.modules.billing.models import Invoice

async def benefit_financial_summary(session, organization_id, branch_id, start, end):
    delivery_sign=case((BenefitEvent.event_type=="REDEEMED",1),else_=-1)
    delivery=(await session.execute(select(
        func.coalesce(func.sum(delivery_sign*BenefitEvent.net_value),0),
        func.coalesce(func.sum(delivery_sign*BenefitEvent.tax_value),0),
    ).where(BenefitEvent.organization_id==organization_id,BenefitEvent.branch_id==branch_id,
        BenefitEvent.event_type.in_(["REDEEMED","RESTORED"]),
        BenefitEvent.created_at>=start,BenefitEvent.created_at<end))).one()
    member=await session.scalar(select(func.coalesce(func.sum(case(
        (BenefitEvent.event_type=="MEMBERSHIP_USED",BenefitEvent.net_value),else_=-BenefitEvent.net_value)),0)).where(
        BenefitEvent.organization_id==organization_id,BenefitEvent.branch_id==branch_id,
        BenefitEvent.event_type.in_(["MEMBERSHIP_USED","MEMBERSHIP_REVERSED"]),
        BenefitEvent.created_at>=start,BenefitEvent.created_at<end))
    gross=BenefitEvent.net_value+BenefitEvent.tax_value
    balances=select(BenefitEvent.account_id,
        func.sum(case((BenefitEvent.event_type=="GRANTED",gross),else_=0)).label("original"),
        func.sum(case((BenefitEvent.event_type=="REDEEMED",-gross),else_=gross)).label("remaining"),
    ).where(BenefitEvent.organization_id==organization_id,BenefitEvent.event_type.in_(["GRANTED","REDEEMED","RESTORED"])
    ).group_by(BenefitEvent.account_id).subquery()
    unused=(await session.execute(select(func.coalesce(func.sum(balances.c.remaining),0),
        func.coalesce(func.sum(func.greatest(0,func.least(balances.c.remaining,
            Invoice.paid_amount-(balances.c.original-balances.c.remaining)))),0)
    ).select_from(BenefitAccount).join(balances,balances.c.account_id==BenefitAccount.id).join(Invoice,
        (Invoice.id==BenefitAccount.purchase_invoice_id)&(Invoice.organization_id==BenefitAccount.organization_id))
    .where(BenefitAccount.organization_id==organization_id,BenefitAccount.selling_branch_id==branch_id,
        BenefitAccount.kind=="PACKAGE",BenefitAccount.status=="OPEN"))).one()
    return {key:str(value or Decimal("0.00")) for key,value in {
        "package_delivered_net_value":delivery[0],"package_delivered_original_tax":delivery[1],
        "membership_service_discounts":member,"unused_package_allocation_as_of_now":unused[0],
        "unspent_package_funding_as_of_now":unused[1]}.items()}
