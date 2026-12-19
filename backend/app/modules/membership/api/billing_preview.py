"""Authoritative benefit pricing preview; no financial command or mutation."""
from decimal import Decimal
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session
from app.modules.authorization.branch_permissions import ensure_branch_permission
from app.modules.billing.api.invoices import InvoiceCreate
from app.modules.billing.services.business_day import billing_settings
from app.modules.billing.services.invoice_calculations import calculate_discount
from app.modules.membership.services.redemption import prepare_redemption, consume_package, benefit_totals
from app.modules.organization.models.branch import Branch
from app.modules.catalog.models.branch_service import BranchService
from app.modules.catalog.models.service import Service
from app.modules.inventory.models import Product, BranchProductPrice
from app.modules.scheduling.models.appointment import Appointment, AppointmentStatus
from app.modules.scheduling.models.appointment_service import AppointmentService

router=APIRouter(prefix="/billing",tags=["Salon Billing"])

@router.post("/benefit-preview")
async def benefit_preview(request:InvoiceCreate,current:CurrentUserContext=Depends(get_current_user_context),
                          session:AsyncSession=Depends(get_db_session)):
    await ensure_branch_permission(session,current,"BILLING_CREATE",request.branch_id)
    if request.benefit_purchase:
        raise HTTPException(422,"Review a plan purchase through its purchase quote")
    branch=await session.scalar(select(Branch).where(Branch.id==request.branch_id,
        Branch.organization_id==current.organization_id,Branch.status=="ACTIVE"))
    if branch is None:raise HTTPException(404,"Branch not found")
    policy=await billing_settings(session,current.organization_id,branch.id)
    tax=Decimal(policy["default_tax_rate_percent"]) if request.tax_rate_percent is None else request.tax_rate_percent
    if tax!=Decimal(policy["default_tax_rate_percent"]):
        await ensure_branch_permission(session,current,"BILLING_TAX_OVERRIDE",branch.id)
    if request.discount_value or any(x.discount_value for x in [*request.lines,*request.product_lines]):
        await ensure_branch_permission(session,current,"BILLING_DISCOUNT",branch.id)
    sources={}
    if request.appointment_id:
        await ensure_branch_permission(session,current,"APPOINTMENT_VIEW",branch.id)
        visit=await session.scalar(select(Appointment).where(Appointment.id==request.appointment_id,
            Appointment.organization_id==current.organization_id,Appointment.branch_id==branch.id))
        if visit is None or visit.status!=AppointmentStatus.COMPLETED or visit.customer_id!=request.customer_id:
            raise HTTPException(409,"Review the completed appointment and its customer before checkout")
        sources={x.id:x for x in await session.scalars(select(AppointmentService).where(
            AppointmentService.organization_id==current.organization_id,AppointmentService.appointment_id==visit.id,
            AppointmentService.status=="COMPLETED"))}
        if set(sources)!={x.appointment_service_id for x in request.lines}:
            raise HTTPException(422,"Include every completed service exactly once")
    stamp=await session.scalar(select(func.clock_timestamp()))
    context=await prepare_redemption(session,current,request,branch,stamp)
    rows=[];subtotal=Decimal(0);prepaid=Decimal(0);discounts=Decimal(0)
    for line in request.lines:
        entry=(await session.execute(select(BranchService,Service).join(Service,
            (Service.id==BranchService.service_id)&(Service.organization_id==BranchService.organization_id)).where(
            BranchService.id==line.branch_service_id,BranchService.organization_id==current.organization_id,
            BranchService.branch_id==branch.id))).first()
        if not entry or (not request.appointment_id and (not entry[0].status or entry[1].status!="ACTIVE")):
            raise HTTPException(422,"Service is unavailable at this branch")
        offered,service=entry;source=sources.get(line.appointment_service_id)
        if source and (source.branch_service_id!=offered.id or source.quantity!=line.quantity or
                       (line.unit_price is not None and line.unit_price!=source.unit_price)):
            raise HTTPException(422,"Retain the appointment's delivered quantity and agreed price")
        price=source.unit_price if source else line.unit_price if line.unit_price is not None else offered.price
        if not source and price!=offered.price:
            await ensure_branch_permission(session,current,"BILLING_PRICE_OVERRIDE",branch.id)
        gross=price*line.quantity;covered,_=consume_package(context,line,service.id,price)
        discount=calculate_discount(gross-covered,line.discount_type,line.discount_value)
        rows.append({"branch_service_id":offered.id,"appointment_service_id":line.appointment_service_id,
            "quantity":line.quantity,"unit_price":price,"prepaid_amount":covered,"discount_amount":discount,
            "line_total":gross-covered-discount})
        subtotal+=gross;prepaid+=covered;discounts+=discount
    if request.product_lines:
        await ensure_branch_permission(session,current,"PRODUCT_SELL",branch.id)
    for line in request.product_lines:
        price_row=(await session.execute(select(Product,BranchProductPrice).join(BranchProductPrice,
            (BranchProductPrice.product_id==Product.id)&(BranchProductPrice.organization_id==Product.organization_id)).where(
            Product.organization_id==current.organization_id,Product.id==line.product_id,Product.status=="ACTIVE",
            Product.product_type=="RETAIL",BranchProductPrice.branch_id==branch.id,BranchProductPrice.status=="ACTIVE"))).first()
        if not price_row:raise HTTPException(422,"Retail item is unavailable at this branch")
        price=line.unit_price if line.unit_price is not None else price_row[1].price
        if price!=price_row[1].price:await ensure_branch_permission(session,current,"BILLING_PRICE_OVERRIDE",branch.id)
        gross=price*line.quantity;discount=calculate_discount(gross,line.discount_type,line.discount_value)
        rows.append({"product_id":line.product_id,"quantity":line.quantity,"unit_price":price,
            "discount_amount":discount,"line_total":gross-discount})
        subtotal+=gross;discounts+=discount
    _,discount,tax,total=benefit_totals(context,rows,subtotal,prepaid,discounts,request.discount_type,request.discount_value,tax)
    return {"subtotal":str(subtotal),"prepaid_amount":str(prepaid),"discount_amount":str(discount),
        "tax_amount":str(tax),"total_amount":str(total),
        "lines":[{key:str(value) if isinstance(value,Decimal) else value for key,value in row.items()} for row in rows]}
