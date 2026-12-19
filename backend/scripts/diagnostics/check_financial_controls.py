"""Actual API correction, policy and close scenarios in the owned rehearsal database."""
import asyncio
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo


async def check_controls(call,post,bill,a,b,customer,org,session_factory,client,headers):
    from sqlalchemy import select,func
    from app.modules.billing.models import Invoice,InvoicePayment,CustomerDepositTransaction
    from app.modules.billing.models.financial_controls import InvoiceCredit,PaymentReturn
    from app.modules.billing.models.financial_command import FinancialCommand
    from app.modules.configuration.models.configuration_audit_event import ConfigurationAuditEvent
    cases=[]
    def check(value,label):
        if not value:raise AssertionError(label)
        cases.append(label)
    def intent(**values):
        return {"idempotency_key":str(uuid4()),"reason":"Fixture correction",**values}
    async def invoice(**values):
        return await post("/billing/invoices",bill(**values),"manager")
    async def details(item):
        return await call("GET","/billing/invoices/"+item["id"])
    async def credit(item,body,expect=201,actor="manager"):
        return await post("/billing/invoices/"+item["id"]+"/credits",body,actor,expect)
    paid=await invoice(tax_rate_percent="18",payments=[{"amount":"1180","method":"CASH"}])
    request=intent(amount="118",returns=[{"payment_id":paid["payments"][0]["id"],"amount":"118"}])
    await credit(paid,request,403,"cashier")
    await post(f"/billing/branches/{a.id}/settings",{"idempotency_key":str(uuid4()),"default_tax_rate_percent":"18","allow_credit_sales":True},expect=403)
    check(True,"cashier cannot credit invoices or change billing policy")
    one,two=await asyncio.gather(credit(paid,request),credit(paid,request))
    check(one==two and one["tax_credit"]=="18.00" and one["invoice"]["paid_amount"]=="1062.00","duplicate credit refunds original payment once and preserves tax")
    await credit(paid,{**request,"amount":"119"},409)
    check((await call("GET",f"/billing/commands/{request['idempotency_key']}",actor="manager"))["response"]==one,"credit receipt recovery preserves original result")
    second=intent(amount="1062",returns=[{"payment_id":paid["payments"][0]["id"],"amount":"1062"}])
    final=await credit(paid,second)
    check(final["invoice"]["status"]=="CREDITED" and final["invoice"]["credited_tax_amount"]=="180.00","full cumulative credit exhausts charge and original tax exactly")
    await credit(paid,intent(amount="0.01"),422)
    unpaid=await invoice()
    voided=await credit(unpaid,intent(amount="1000",kind="VOID"))
    check(voided["invoice"]["status"]=="VOID","void preserves original unpaid bill with linked credit history")
    partial=await invoice(payments=[{"amount":"600","method":"CARD","reference":"ORIGINAL"}])
    await credit(partial,intent(amount="500",returns=[{"payment_id":partial["payments"][0]["id"],"amount":"100"}]),422)
    result=await credit(partial,intent(amount="500",returns=[{"payment_id":partial["payments"][0]["id"],"amount":"100","reference":"REFUND"}]))
    check(result["invoice"]["balance_due"]=="0.00" and result["invoice"]["paid_amount"]=="500.00","credit reduces debt first and returns only the excess with noncash evidence")
    reverse_url=f"/billing/invoices/{partial['id']}/payments/{partial['payments'][0]['id']}/reverse"
    reversal=intent(amount="300",reference="REVERSE")
    responses=await asyncio.gather(*(client.post(reverse_url,json={**reversal,"idempotency_key":str(uuid4())},headers=headers["manager"]) for _ in range(2)))
    check(sorted(r.status_code for r in responses)==[201,422],"concurrent reversals cannot exceed original net payment")
    check((await details(partial))["balance_due"]=="300.00","payment reversal reopens the corrected bill balance")
    deposit_url=f"/billing/customers/{customer.id}/deposits/receipts?branch_id={a.id}"
    source=await post(deposit_url,{"idempotency_key":str(uuid4()),"amount":"100","method":"CASH"})
    dep=await invoice(deposit_amount="100")
    restored=await credit(dep,intent(amount="1000",returns=[{"payment_id":dep["payments"][0]["id"],"amount":"100"}]))
    check(restored["invoice"]["paid_amount"]=="0.00","credit of deposit-funded invoice restores original wallet")
    refund_url=f"/billing/deposit-receipts/{source['id']}/refunds"
    refund=intent(amount="60")
    responses=await asyncio.gather(*(client.post(refund_url,json={**refund,"idempotency_key":str(uuid4())},headers=headers["manager"]) for _ in range(2)))
    check(sorted(r.status_code for r in responses)==[201,422],"concurrent deposit refunds cannot exceed original receipt")
    await post(refund_url,intent(amount="41"),"manager",422)
    check(True,"deposit refund caps both original receipt and remaining branch wallet")
    # Credit transfers carry only reviewed source IDs and the exact reviewed balance.
    source_bill=await invoice()
    carry=bill(lines=[],carry_forward_balance=True,balance_invoice_ids=[source_bill["id"]],expected_carried_balance="1000")
    await post("/billing/invoices/"+source_bill["id"]+"/payments",{"idempotency_key":str(uuid4()),"amount":"100","method":"CASH"})
    await post("/billing/invoices",carry,expect=409)
    carry.update(idempotency_key=str(uuid4()),expected_carried_balance="900")
    moved=await post("/billing/invoices",carry)
    check(moved["balance_carried_amount"]=="900.00","stale carry-forward rejected and explicitly reviewed invoices transfer once")
    await credit(source_bill,intent(amount="1"),409)
    await credit(moved,intent(amount="1"),422)
    check(True,"credits cannot silently erase transferred receivables")
    policy=f"/billing/branches/{a.id}/settings"
    await post(policy,{"idempotency_key":str(uuid4()),"default_tax_rate_percent":"18","allow_credit_sales":False},"manager",200)
    await post("/billing/invoices",bill(),expect=422)
    ordinary=await post("/billing/invoices",bill(payments=[{"amount":"1180","method":"CASH"}]))
    check(ordinary["tax_amount"]=="180.00","cashier inherits branch tax and full-payment policy without override permission")
    await post("/billing/invoices",bill(tax_rate_percent="0"),expect=403)
    await post(policy,{"idempotency_key":str(uuid4()),"default_tax_rate_percent":"0","allow_credit_sales":True},"manager",200)
    check(True,"removing branch tax still requires tax override authority")
    from app.modules.inventory.models import Product,BranchProductPrice,BranchProductBalance,InventoryMovement
    async with session_factory.begin() as db:
        product=Product(organization_id=org.id,product_code="RETAIL-FIXTURE",name="Retail fixture")
        db.add(product);await db.flush()
        db.add(BranchProductPrice(organization_id=org.id,branch_id=a.id,product_id=product.id,price=D("100")))
        db.add(BranchProductBalance(organization_id=org.id,branch_id=a.id,product_id=product.id,quantity_on_hand=D("10")))
    uncommissioned=bill(lines=[],product_lines=[{"product_id":str(product.id),"quantity":2}],
        payments=[{"amount":"200","method":"CASH"}])
    await post("/billing/invoices",uncommissioned,"manager",403)
    from app.modules.configuration.models import CapabilityDefinition,OrganizationCapability
    async with session_factory.begin() as db:
        for key in ("RETAIL_PRODUCTS","INVENTORY_MANAGEMENT"):
            capability=await db.scalar(select(CapabilityDefinition).where(CapabilityDefinition.capability_key==key))
            if capability is None:
                capability=CapabilityDefinition(capability_key=key,name=key,group_key="TEST",
                    classification="OPTIONAL",branch_override_allowed=True)
                db.add(capability);await db.flush()
            db.add(OrganizationCapability(organization_id=org.id,capability_id=capability.id,configured_state="ENABLED"))
    check(True,"retail capability must be commissioned before selling in the fixture")
    retail=await invoice(lines=[],product_lines=[{"product_id":str(product.id),"quantity":2}],
        payments=[{"amount":"200","method":"CASH"}])
    retail_credit=intent(amount="200",return_all_retail=True,returns=[{"payment_id":retail["payments"][0]["id"],"amount":"200"}])
    first,again=await asyncio.gather(credit(retail,retail_credit),credit(retail,retail_credit))
    async with session_factory() as db:
        stock=await db.scalar(select(BranchProductBalance.quantity_on_hand).where(BranchProductBalance.product_id==product.id,BranchProductBalance.branch_id==a.id))
        returned=await db.scalar(select(func.count()).select_from(InventoryMovement).where(InventoryMovement.product_id==product.id,InventoryMovement.movement_type=="RETAIL_RETURN"))
        check(first==again and stock==10 and returned==1,"full retail return restores stock once alongside the financial credit")
    # Close snapshots include new postings on their local date, not original invoice date.
    today=datetime.now(timezone.utc).astimezone(ZoneInfo(a.timezone)).date()
    preview_url=f"/billing/branches/{a.id}/reconciliation?business_date={today}"
    preview=await call("GET",preview_url)
    close_url=f"/billing/branches/{a.id}/close/{today}"
    def close_body(snapshot,**changes):
        return {"idempotency_key":str(uuid4()),"preview_fingerprint":snapshot["fingerprint"],"opening_float":"100",
            "counted":{**snapshot["expected_tenders"],"CASH":str(D(snapshot["expected_tenders"]["CASH"])+100)},**changes}
    stale=close_body(preview["snapshot"])
    latest_bill=await invoice(payments=[{"amount":"1000","method":"CASH"}])
    await post(close_url,stale,"manager",409)
    check(True,"close rejects a preview invalidated by subsequent financial activity")
    preview=await call("GET",preview_url)
    body=close_body(preview["snapshot"])
    await post(close_url,body,expect=403)
    wrong={**body,"counted":{**body["counted"],"CASH":str(D(body["counted"]["CASH"])+1)}}
    await post(close_url,wrong,"manager",422)
    check(True,"closing requires dedicated permission and an explanation for variance")
    closed=await post(close_url,body,"manager")
    check(not any(D(v) for v in closed["variance"].values()),"daily close reconciles collections refunds and opening cash")
    await post("/billing/invoices",bill(),expect=409)
    await post(deposit_url,{"idempotency_key":str(uuid4()),"amount":"10","method":"CASH"},expect=409)
    check(True,"closed day blocks new bills and deposit receipts")
    replay=await credit(paid,request)
    check(replay==one,"committed credit replay remains recoverable after the day is closed")
    await post(f"/billing/closes/{closed['id']}/reopen",intent(),"manager",200)
    newpreview=await call("GET",preview_url)
    newbody=close_body(newpreview["snapshot"])
    contenders=await asyncio.gather(
        client.post(close_url,json=newbody,headers=headers["manager"]),
        client.post("/billing/invoices",json=bill(payments=[{"amount":"1000","method":"CASH"}]),headers=headers["cashier"]))
    statuses=[r.status_code for r in contenders]
    check(statuses in ([201,409],[409,201]),"simultaneous close and sale either close first or invalidate the preview")
    preview=await call("GET",preview_url)
    if not any(not c["reopened_at"] for c in preview["closes"]):
        await post(close_url,close_body(preview["snapshot"]),"manager")
        preview=await call("GET",preview_url)
    check(len(preview["closes"])==2 and preview["closes"][-1]["reopened_at"] is not None,"reopen and reclose retain prior close history")
    await call("GET",f"/billing/branches/{b.id}/reconciliation?business_date={today}",expect=403)
    check(True,"reconciliation cannot cross assigned branch scope")
    report=await call("GET",f"/reports/sales-revenue?branch_id={a.id}&from_date={today-timedelta(days=1)}&to_date={today}")
    data=report["results"][0]
    check(D(data["credits_issued"])>0 and D(data["payment_returns"])>0 and data["deposit_refunds"]=="60.00","sales report includes posted credits payment returns and deposit refunds")
    async with session_factory() as db:
        rows=(await db.scalars(select(Invoice).where(Invoice.organization_id==org.id))).all()
        for row in rows:
            payments=await db.scalar(select(func.coalesce(func.sum(InvoicePayment.amount),0)).where(InvoicePayment.organization_id==org.id,InvoicePayment.invoice_id==row.id))
            returns=await db.scalar(select(func.coalesce(func.sum(PaymentReturn.amount),0)).where(PaymentReturn.organization_id==org.id,PaymentReturn.invoice_id==row.id))
            credits=await db.scalar(select(func.coalesce(func.sum(InvoiceCredit.amount),0)).where(InvoiceCredit.organization_id==org.id,InvoiceCredit.invoice_id==row.id))
            check(payments-returns==row.paid_amount and credits==row.credited_amount,"net financial projection matches immutable entries: "+row.invoice_number)
        commands=await db.scalar(select(func.count()).select_from(FinancialCommand).where(FinancialCommand.organization_id==org.id))
        audits=(await db.scalars(select(ConfigurationAuditEvent).where(ConfigurationAuditEvent.organization_id==org.id))).all()
        check(len([r for r in audits if r.details and r.details.get("domain")=="billing"])==commands,"all corrections policies and closes have correlated audit events")
    return cases
