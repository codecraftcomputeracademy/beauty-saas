"""Actual inventory API/concurrency checks; disposable PostgreSQL only."""
import asyncio
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
from secrets import token_urlsafe
import sys
from uuid import uuid4
from check_authorization import validate_environment


async def run():
    marker = validate_environment()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from httpx import ASGITransport, AsyncClient
    from sqlalchemy import select, text, func
    from sqlalchemy.exc import DBAPIError
    from main import app
    from app.database import AsyncSessionLocal, engine
    from app.core.security import hash_password
    from app.modules.organization.models.organization import Organization
    from app.modules.organization.models.branch import Branch
    from app.modules.identity.models.user import User
    from app.modules.authorization.models.permission import Permission
    from app.modules.authorization.models.role import Role
    from app.modules.authorization.models.role_permission import RolePermission
    from app.modules.authorization.models.role_assignment import RoleAssignment
    from app.modules.configuration.models import CapabilityDefinition, OrganizationCapability, ConfigurationAuditEvent
    from app.modules.inventory.models import Product, InventoryMovement, InventoryTransfer, InventoryCommand, BranchProductBalance
    passed = []
    def check(value, label):
        if not value:
            raise AssertionError(label)
        passed.append(label)
    secret = token_urlsafe(24)
    codes = ["INVENTORY_VIEW","INVENTORY_ADJUST","INVENTORY_TRANSFER","PRODUCT_VIEW","PRODUCT_CREATE",
             "SUPPLIER_VIEW","SUPPLIER_CREATE","SUPPLIER_UPDATE","PURCHASE_ORDER_VIEW","PURCHASE_ORDER_CREATE",
             "PURCHASE_ORDER_UPDATE","PURCHASE_ORDER_RECEIVE","PURCHASE_ORDER_CANCEL","SUPPLIER_RETURN_VIEW","SUPPLIER_RETURN_CREATE","PRODUCT_PRICE_MANAGE","PRODUCT_SELL","BILLING_CREATE","BILLING_VIEW","BILLING_REFUND"]
    async with AsyncSessionLocal.begin() as db:
        if await db.scalar(text("SELECT current_setting('beauty.rehearsal_id',true)")) != marker:
            raise RuntimeError("Disposable database ownership mismatch")
        org = Organization(client_id=marker, code=marker, name="Inventory fixture", slug=marker, hostname="inventory.invalid", validity_until=date.today()+timedelta(days=30))
        foreign = Organization(client_id=marker+"f", code=marker+"f", name="Foreign", slug=marker+"f", hostname="stock-foreign.invalid", validity_until=date.today()+timedelta(days=30))
        db.add_all([org,foreign]); await db.flush()
        a = Branch(organization_id=org.id, code="A", name="Allowed", timezone="Asia/Kolkata", currency_code="INR")
        b = Branch(organization_id=org.id, code="B", name="Other branch", timezone="Asia/Kolkata", currency_code="INR")
        db.add_all([a,b]); await db.flush()
        users = {}
        for name in ("manager","clerk","reader"):
            users[name] = User(organization_id=org.id, username=name, password_hash=hash_password(secret))
            db.add(users[name])
        await db.flush()
        for code in codes:
            if await db.scalar(select(Permission).where(Permission.code==code)) is None:
                db.add(Permission(code=code, name=code, module=code.split("_")[0]))
        await db.flush()
        perms = {p.code:p.id for p in await db.scalars(select(Permission))}
        for name, grants, scope in (
            ("manager", codes, None),
            ("clerk", ["INVENTORY_VIEW","INVENTORY_ADJUST","INVENTORY_TRANSFER","PURCHASE_ORDER_VIEW","PURCHASE_ORDER_CREATE","PURCHASE_ORDER_RECEIVE"], a.id),
            ("reader", ["INVENTORY_VIEW"], a.id),
        ):
            role = Role(organization_id=org.id, code=name, name=name, role_type="CUSTOM")
            db.add(role); await db.flush()
            db.add_all([RolePermission(role_id=role.id, permission_id=perms[code]) for code in grants])
            db.add(RoleAssignment(organization_id=org.id, user_id=users[name].id, role_id=role.id, branch_id=scope))
        for key in ("RETAIL_PRODUCTS","INVENTORY_MANAGEMENT"):
            capability = await db.scalar(select(CapabilityDefinition).where(CapabilityDefinition.capability_key==key))
            if capability is None:
                capability = CapabilityDefinition(capability_key=key, name=key, group_key="TEST", classification="OPTIONAL", branch_override_allowed=True)
                db.add(capability); await db.flush()
            db.add(OrganizationCapability(organization_id=org.id, capability_id=capability.id, configured_state="ENABLED"))
        other = Product(organization_id=foreign.id, product_code="FOREIGN", name="Foreign", product_type="BACKBAR")
        db.add(other)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://inventory.invalid") as client:
        tokens = {}
        for name in users:
            res = await client.post("/auth/login", json={"hostname":"inventory.invalid","username":name,"password":secret})
            if res.status_code != 200:
                raise AssertionError("Fixture login failed: "+res.text[:500])
            tokens[name] = {"Authorization":"Bearer "+res.json()["access_token"]}
        async def call(method, path, body=None, actor="manager", expect=200):
            res = await client.request(method, path, json=body, headers=tokens[actor])
            if res.status_code != expect:
                raise AssertionError(f"{method} {path}: expected {expect}, got {res.status_code}: {res.text[:1000]}")
            return res.json()
        def intent(**values): return {"idempotency_key":str(uuid4()), **values}
        async def post(path, body, actor="manager", expect=201): return await call("POST",path,body,actor,expect)
        p = await post("/inventory/products", {"product_code":"P1","name":"Backbar 50%_","product_type":"BACKBAR"})
        q = await post("/inventory/products", {"product_code":"P2","name":"Second product","product_type":"BACKBAR"})
        async def adjust(product, qty, branch=a.id, **overrides):
            return await post("/inventory/stock/adjustments", intent(branch_id=str(branch),product_id=product["id"],quantity_delta=str(qty),reason="Counted opening",**overrides))
        async def stock(branch=a.id):
            return {row["id"]:row for row in (await call("GET","/inventory/stock?branch_id="+str(branch)))["items"]}
        opening = intent(branch_id=str(a.id), product_id=p["id"], quantity_delta="20.001", reason="Opening")
        first, again = await asyncio.gather(post("/inventory/stock/adjustments",opening), post("/inventory/stock/adjustments",opening))
        check(first == again, "identical concurrent adjustments return original result")
        await post("/inventory/stock/adjustments",{**opening,"quantity_delta":"20.002"},expect=409)
        check(True, "third decimal binds command intent")
        await adjust(q,10); await adjust(p,10,b.id)
        recovery = await call("GET","/inventory/commands/"+opening["idempotency_key"],actor="clerk")
        check(recovery["response"]==first, "lost adjustment response recovers original result")
        await call("GET","/inventory/commands/"+opening["idempotency_key"],actor="reader",expect=403)
        await post("/inventory/stock/adjustments",intent(branch_id=str(b.id),product_id=p["id"],quantity_delta="1",reason="Denied"),actor="clerk",expect=403)
        await post("/inventory/stock/adjustments",intent(branch_id=str(a.id),product_id=str(other.id),quantity_delta="1",reason="Denied"),expect=404)
        check(True, "stock actions and recovery enforce branch and tenant authority")
        lookup = await call("GET","/inventory/lookups?branch_id="+str(a.id),actor="clerk")
        check(len(lookup["products"])==2, "branch clerk gets operational product lookup without product-master authority")
        branches = await call("GET","/inventory/branches",actor="clerk")
        check([r["id"] for r in branches]==[str(a.id)], "inventory branch context excludes unassigned branch")
        transfer = intent(source_branch_id=str(a.id), destination_branch_id=str(b.id), product_id=p["id"], quantity="2", reason="Rebalance")
        one, two = await asyncio.gather(post("/inventory/transfers",transfer),post("/inventory/transfers",transfer))
        check(one==two, "transfer retries return original paired quantities")
        headers = await call("GET","/inventory/transfers?branch_id="+str(a.id))
        check(len(headers)==1 and headers[0]["id"]==one["id"], "transfer persists header with paired movement history")
        await call("GET","/inventory/commands/"+transfer["idempotency_key"],actor="clerk",expect=403)
        check(True,"transfer recovery requires both branch scopes")
        await asyncio.wait_for(asyncio.gather(
            post("/inventory/transfers",intent(source_branch_id=str(a.id),destination_branch_id=str(b.id),product_id=q["id"],quantity="1",reason="To other")),
            post("/inventory/transfers",intent(source_branch_id=str(b.id),destination_branch_id=str(a.id),product_id=p["id"],quantity="1",reason="To source")),
        ), 15)
        check(True,"opposite branch transfers complete without deadlock")
        reviewed = (await stock())[p["id"]]
        await adjust(p,1); await adjust(p,-1)
        stale = intent(branch_id=str(a.id),product_id=p["id"],quantity_counted=reviewed["quantity_on_hand"],expected_revision=reviewed["revision"],reason="Stale count")
        await post("/inventory/stock/counts",stale,expect=409)
        check(True,"count rejects intervening activity even when net quantity is unchanged")
        reviewed = await stock()
        count = intent(branch_id=str(a.id),count_number="COUNT-1",reason="Physical count",
            lines=[{"product_id":pid,"quantity_counted":row["quantity_on_hand"],"expected_revision":row["revision"]} for pid,row in reviewed.items()])
        result, replay = await asyncio.gather(post("/inventory/stock/count-sessions",count),post("/inventory/stock/count-sessions",count))
        check(result==replay and result["line_count"]==2, "zero-variance count retains full replayable evidence")
        await adjust(q,1)
        bad = {**count,"idempotency_key":str(uuid4()),"count_number":"STALE-ALL"}
        bad["lines"]=[{**line,"quantity_counted":"0"} for line in count["lines"]]
        await post("/inventory/stock/count-sessions",bad,expect=409)
        check((await stock())[p["id"]]["quantity_on_hand"]==reviewed[p["id"]]["quantity_on_hand"], "one stale count line rolls back the complete session")
        reviewed=(await stock())[p["id"]]
        competing=[intent(branch_id=str(a.id),product_id=p["id"],quantity_counted=str(n),expected_revision=reviewed["revision"],reason="Two desks") for n in (18,19)]
        res=await asyncio.gather(*[client.post("/inventory/stock/counts",json=body,headers=tokens["manager"]) for body in competing])
        check(sorted(r.status_code for r in res)==[201,409],"concurrent absolute counts cannot overwrite one another")
        supplier=await post("/inventory/suppliers",{"supplier_code":"S1","name":"Supplier"})
        update={"expected_updated_at":supplier["updated_at"],"name":"Updated"}
        supplier=await call("PATCH","/inventory/suppliers/"+supplier["id"],update)
        await call("PATCH","/inventory/suppliers/"+supplier["id"],update,expect=409)
        check(True,"stale supplier edits require fresh review")
        order_body=intent(branch_id=str(a.id),supplier_id=supplier["id"],order_number="PO1",lines=[{"product_id":p["id"],"ordered_quantity":"10"}])
        order, duplicate=await asyncio.gather(post("/inventory/purchase-orders",order_body),post("/inventory/purchase-orders",order_body))
        check(order==duplicate,"purchase order create retries retain original lines")
        order_path="/inventory/purchase-orders/"+order["id"]
        async def latest_order():
            return next(o for o in await call("GET","/inventory/purchase-orders?branch_id="+str(a.id)) if o["id"]==order["id"])
        line=order["lines"][0]["id"]
        receipts=[intent(receipt_number="GRN"+str(i),lines=[{"purchase_order_line_id":line,"quantity":"7"}]) for i in range(2)]
        res=await asyncio.gather(*[client.post(order_path+"/receipts",json=body,headers=tokens["manager"]) for body in receipts])
        check(sorted(r.status_code for r in res)==[201,409],"concurrent goods receipts cannot exceed ordered quantity")
        good=receipts[next(i for i,r in enumerate(res) if r.status_code==201)]
        check(await post(order_path+"/receipts",good)==res[next(i for i,r in enumerate(res) if r.status_code==201)].json(),"goods receipt replay preserves original status")
        await call("PATCH",order_path,{"expected_updated_at":order["updated_at"],"order_number":"STALE"},expect=409)
        check(True,"receipt invalidates purchase edit review")
        returns=[intent(return_number="RET"+str(i),reason="Damaged",lines=[{"purchase_order_line_id":line,"quantity":"5"}]) for i in range(2)]
        res=await asyncio.gather(*[client.post(order_path+"/returns",json=body,headers=tokens["manager"]) for body in returns])
        check(sorted(r.status_code for r in res)==[201,409],"concurrent supplier returns cannot exceed received quantity")
        order=await latest_order()
        close=intent(expected_updated_at=order["updated_at"],reason="Supplier cannot fulfil remainder")
        closed=await call("POST",order_path+"/cancel",close)
        check(closed["status"]=="CLOSED" and await call("POST",order_path+"/cancel",close)==closed,"partial order closes with original quantities and retry result retained")
        await post(order_path+"/receipts",intent(receipt_number="LATE",lines=[{"purchase_order_line_id":line,"quantity":"1"}]),expect=409)
        await post(order_path+"/returns",intent(return_number="AFTER-CLOSE",reason="Return after closure",lines=[{"purchase_order_line_id":line,"quantity":"1"}]))
        check(True,"closed order rejects new receipts but permits eligible supplier return")
        receipt_history = await call("GET",order_path+"/receipts")
        check(len(receipt_history)==1 and receipt_history[0]["lines"][0]["quantity"]=="7.000","goods receipt history retains original delivery quantities")
        race_order = await post("/inventory/purchase-orders",intent(branch_id=str(a.id),supplier_id=supplier["id"],
            order_number="PO-RACE",lines=[{"product_id":p["id"],"ordered_quantity":"4"}]))
        race_path="/inventory/purchase-orders/"+race_order["id"]
        race_line=race_order["lines"][0]["id"]
        await post(race_path+"/receipts",intent(receipt_number="RACE-FIRST",lines=[{"purchase_order_line_id":race_line,"quantity":"1"}]))
        race_order=next(o for o in await call("GET","/inventory/purchase-orders?branch_id="+str(a.id)) if o["id"]==race_order["id"])
        rclose, rreceive=await asyncio.gather(
            client.post(race_path+"/cancel",headers=tokens["manager"],json=intent(expected_updated_at=race_order["updated_at"],reason="Close remaining")),
            client.post(race_path+"/receipts",headers=tokens["manager"],json=intent(receipt_number="RACE-SECOND",lines=[{"purchase_order_line_id":race_line,"quantity":"1"}])))
        check((rclose.status_code,rreceive.status_code) in [(200,409),(409,201)],"close and receipt serialize without accepting stale close review")
        await post("/inventory/stock/adjustments",intent(branch_id=str(a.id),product_id=p["id"],quantity_delta="-999999",reason="Insufficient"),expect=409)
        check(True,"stock cannot be adjusted below zero")
        retail=await post("/inventory/products",{"product_code":"RETAIL","name":"Retail fixture"})
        await call("PUT","/inventory/branch-prices/"+retail["id"]+"?branch_id="+str(a.id),{"price":"100"})
        await adjust(retail,10)
        before=(await stock())[retail["id"]]
        sale=await post("/billing/invoices",intent(branch_id=str(a.id),lines=[],
            product_lines=[{"product_id":retail["id"],"quantity":2}],payments=[{"amount":"200","method":"CASH"}]))
        after_sale=(await stock())[retail["id"]]
        check(Decimal(after_sale["quantity_on_hand"])==8 and after_sale["revision"]>before["revision"],"retail sale advances the same stock count revision")
        credit_body=intent(amount="200",reason="Retail return",return_all_retail=True,returns=[{"payment_id":sale["payments"][0]["id"],"amount":"200"}])
        one_credit,two_credit=await asyncio.gather(post("/billing/invoices/"+sale["id"]+"/credits",credit_body),post("/billing/invoices/"+sale["id"]+"/credits",credit_body))
        after_credit=(await stock())[retail["id"]]
        check(one_credit==two_credit and Decimal(after_credit["quantity_on_hand"])==10 and after_credit["revision"]>after_sale["revision"],
            "retail return advances revision once and retries preserve stock")
        await post("/inventory/stock/counts",intent(branch_id=str(a.id),product_id=retail["id"],quantity_counted="10",
            expected_revision=before["revision"],reason="Before sale and return"),expect=409)
        check(True,"physical count cannot erase a retail sale and return with equal net stock")
        for branch in (a.id,b.id):
            report=await call("GET","/inventory/stock/reconciliation?branch_id="+str(branch))
            check(report["status"]=="PASS","stock balances reconcile to immutable movements: "+str(branch))
        async with AsyncSessionLocal() as db:
            movement=await db.scalar(select(InventoryMovement.id).where(InventoryMovement.organization_id==org.id))
            try:
                await db.execute(text("UPDATE inventory_movements SET reason='rewrite' WHERE id=:id"),{"id":movement})
                await db.commit()
                raise AssertionError("Posted movement was editable")
            except DBAPIError:
                await db.rollback()
            check(True,"PostgreSQL rejects rewriting posted stock evidence")
            total=await db.scalar(select(func.count()).select_from(InventoryCommand).where(InventoryCommand.organization_id==org.id))
            audits=await db.scalar(select(func.count()).select_from(ConfigurationAuditEvent).where(
                ConfigurationAuditEvent.organization_id==org.id, ConfigurationAuditEvent.details["operation_key"].astext.is_not(None), ConfigurationAuditEvent.details["domain"].astext=="inventory"))
            check(total==audits,"every committed inventory command has one correlated audit event")
    await engine.dispose()
    return {"status":"pass","cases_passed":len(passed),"cases":passed,"fixtures":"Owned disposable database only"}


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()),indent=2))
