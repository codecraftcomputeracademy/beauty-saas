from decimal import Decimal
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_permission
from app.modules.inventory.models import (
    BranchProductBalance, GoodsReceipt, GoodsReceiptLine, InventoryMovement,
    Product, PurchaseOrder, PurchaseOrderLine, Supplier, SupplierReturn, SupplierReturnLine,
)
from app.modules.organization.models.branch import Branch
from app.modules.authorization.branch_permissions import accessible_branch_ids, ensure_branch_permission

from app.modules.inventory.services.commands import begin_command, finish_command, checked_quantity, check_version, audit

router = APIRouter(prefix="/inventory", tags=["Inventory Procurement"])


class SupplierInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    supplier_code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=180)
    contact_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)


class SupplierUpdate(BaseModel):
    expected_updated_at: AwareDatetime
    model_config = ConfigDict(str_strip_whitespace=True)
    supplier_code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=180)
    contact_name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    status: str | None = Field(default=None, pattern="^(ACTIVE|INACTIVE)$")

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set - {"expected_updated_at"}:
            raise ValueError("Provide at least one supplier field to update")
        for key in ("supplier_code", "name", "status"):
            if key in self.model_fields_set and getattr(self, key) is None:
                raise ValueError(f"{key} cannot be null")
        return self


class PurchaseOrderLineInput(BaseModel):
    product_id: UUID
    ordered_quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)


class PurchaseOrderInput(BaseModel):
    idempotency_key: UUID
    model_config = ConfigDict(str_strip_whitespace=True)
    branch_id: UUID
    supplier_id: UUID
    order_number: str = Field(min_length=1, max_length=50)
    lines: list[PurchaseOrderLineInput] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_products(self):
        ids = [line.product_id for line in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("Each product can appear only once on a purchase order")
        return self


class PurchaseOrderUpdate(BaseModel):
    expected_updated_at: AwareDatetime
    model_config = ConfigDict(str_strip_whitespace=True)
    supplier_id: UUID | None = None
    order_number: str | None = Field(default=None, min_length=1, max_length=50)
    lines: list[PurchaseOrderLineInput] | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def validate_update(self):
        if not self.model_fields_set - {"expected_updated_at"}:
            raise ValueError("Provide at least one purchase order field to update")
        for key in ("supplier_id", "order_number", "lines"):
            if key in self.model_fields_set and getattr(self, key) is None:
                raise ValueError(f"{key} cannot be null")
        if self.lines is not None and len({line.product_id for line in self.lines}) != len(self.lines):
            raise ValueError("Each product can appear only once on a purchase order")
        return self


class GoodsReceiptLineInput(BaseModel):
    purchase_order_line_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)


class GoodsReceiptInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    receipt_number: str = Field(min_length=1, max_length=50)
    idempotency_key: UUID
    lines: list[GoodsReceiptLineInput] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_lines(self):
        ids = [line.purchase_order_line_id for line in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("Each purchase order line can appear only once per receipt")
        return self


class SupplierReturnLineInput(BaseModel):
    purchase_order_line_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)


class SupplierReturnInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    return_number: str = Field(min_length=1, max_length=50)
    reason: str = Field(min_length=1, max_length=250)
    idempotency_key: UUID
    lines: list[SupplierReturnLineInput] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def unique_lines(self):
        ids = [line.purchase_order_line_id for line in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("Each purchase order line can appear only once per return")
        return self


class OrderCloseInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    expected_updated_at: AwareDatetime
    idempotency_key: UUID
    reason: str = Field(min_length=1, max_length=250)


def _supplier_out(row: Supplier) -> dict:
    return {"id": str(row.id), "supplier_code": row.supplier_code, "name": row.name, "contact_name": row.contact_name, "email": row.email, "phone": row.phone, "status": row.status, "updated_at": row.updated_at.isoformat()}


async def _purchase_orders_out(session: AsyncSession, orders: list[PurchaseOrder]) -> list[dict]:
    if not orders:
        return []
    organization_id, ids = orders[0].organization_id, [order.id for order in orders]
    rows = (await session.execute(select(PurchaseOrderLine, Product.name, Product.product_code, Product.unit_of_measure)
        .join(Product, (Product.id == PurchaseOrderLine.product_id) & (Product.organization_id == PurchaseOrderLine.organization_id))
        .where(PurchaseOrderLine.purchase_order_id.in_(ids), PurchaseOrderLine.organization_id == organization_id)
        .order_by(Product.name, PurchaseOrderLine.id))).all()
    returned = dict((await session.execute(select(SupplierReturnLine.purchase_order_line_id, func.sum(SupplierReturnLine.quantity))
        .where(SupplierReturnLine.purchase_order_id.in_(ids), SupplierReturnLine.organization_id == organization_id)
        .group_by(SupplierReturnLine.purchase_order_line_id))).all())
    by_order = {}
    for line, name, code, uom in rows:
        by_order.setdefault(line.purchase_order_id, []).append({
            "id":str(line.id), "product_id":str(line.product_id), "product_name":name, "product_code":code, "unit_of_measure":uom,
            "ordered_quantity":str(line.ordered_quantity), "received_quantity":str(line.received_quantity),
            "remaining_quantity":str(line.ordered_quantity-line.received_quantity),
            "returnable_quantity":str(line.received_quantity-returned.get(line.id,Decimal("0"))),
        })
    return [{"id":str(order.id), "branch_id":str(order.branch_id), "supplier_id":str(order.supplier_id),
        "supplier_name":order.supplier_name_snapshot, "order_number":order.order_number, "status":order.status,
        "created_at":order.created_at.isoformat(), "updated_at":order.updated_at.isoformat(), "close_reason":order.close_reason,
        "lines":by_order.get(order.id,[])} for order in orders]


async def _purchase_order_out(session: AsyncSession, order: PurchaseOrder) -> dict:
    return (await _purchase_orders_out(session,[order]))[0]


@router.get("/suppliers", dependencies=[Depends(require_permission("SUPPLIER_VIEW"))])
async def list_suppliers(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    rows = (await session.execute(select(Supplier).where(Supplier.organization_id == current.organization_id).order_by(Supplier.name))).scalars().all()
    return [_supplier_out(row) for row in rows]


@router.post("/suppliers", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("SUPPLIER_CREATE"))])
async def create_supplier(request: SupplierInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    row = Supplier(
        organization_id=current.organization_id, supplier_code=request.supplier_code.upper(), name=request.name,
        contact_name=request.contact_name or None, email=request.email or None, phone=request.phone or None, status="ACTIVE",
    )
    session.add(row)
    try:
        await session.flush()
        audit(session, current, None, "SUPPLIER_CREATED", row.id)
        await session.commit()
        await session.refresh(row)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Supplier code already exists") from exc
    return _supplier_out(row)


@router.patch("/suppliers/{supplier_id}")
async def update_supplier(supplier_id: UUID, request: SupplierUpdate, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session), _permission: None = Depends(require_permission("SUPPLIER_UPDATE"))):
    row = (await session.execute(select(Supplier).where(
        Supplier.id == supplier_id, Supplier.organization_id == current.organization_id,
    ).with_for_update())).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Supplier not found")
    check_version(row, request.expected_updated_at)
    values = request.model_dump(exclude_unset=True, exclude={"expected_updated_at"})
    if "supplier_code" in values and values["supplier_code"] is not None:
        values["supplier_code"] = values["supplier_code"].upper()
    for key, value in values.items():
        if key in {"contact_name", "email", "phone"} and value == "":
            value = None
        setattr(row, key, value)
    row.updated_at = func.clock_timestamp()
    audit(session, current, None, "SUPPLIER_UPDATED", row.id)
    try:
        await session.commit()
        await session.refresh(row)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Supplier code already exists") from exc
    return _supplier_out(row)


@router.get("/purchase-orders")
async def list_purchase_orders(branch_id: UUID, limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0), current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "PURCHASE_ORDER_VIEW", branch_id)
    orders = (await session.execute(select(PurchaseOrder).where(
        PurchaseOrder.organization_id == current.organization_id, PurchaseOrder.branch_id == branch_id,
    ).order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.id).offset(offset).limit(limit))).scalars().all()
    return await _purchase_orders_out(session, orders)


@router.post("/purchase-orders", status_code=status.HTTP_201_CREATED)
async def create_purchase_order(request: PurchaseOrderInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "PURCHASE_ORDER_CREATE", request.branch_id)
    digest, replay = await begin_command(session, current, request.branch_id, request, "ORDER_CREATED", request.branch_id)
    if replay is not None:
        return replay
    branch = (await session.execute(select(Branch).where(
        Branch.id == request.branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE",
    ))).scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Active branch not found")
    supplier = (await session.execute(select(Supplier).where(
        Supplier.id == request.supplier_id, Supplier.organization_id == current.organization_id, Supplier.status == "ACTIVE",
    ))).scalar_one_or_none()
    if supplier is None:
        raise HTTPException(status_code=404, detail="Active supplier not found")
    product_ids = [line.product_id for line in request.lines]
    active_products = (await session.execute(select(Product.id).where(
        Product.id.in_(product_ids), Product.organization_id == current.organization_id, Product.status == "ACTIVE",
    ))).scalars().all()
    if len(active_products) != len(set(product_ids)):
        raise HTTPException(status_code=422, detail="One or more products are inactive or unavailable")
    order = PurchaseOrder(
        id=uuid4(), organization_id=current.organization_id, branch_id=request.branch_id,
        supplier_id=request.supplier_id, supplier_name_snapshot=supplier.name,
        order_number=request.order_number.upper(), status="ORDERED",
        created_by_user_id=current.user_id,
    )
    session.add(order)
    await session.flush()
    session.add_all([PurchaseOrderLine(
        id=uuid4(), organization_id=current.organization_id, purchase_order_id=order.id,
        product_id=line.product_id, ordered_quantity=line.ordered_quantity, received_quantity=Decimal("0"),
    ) for line in request.lines])
    try:
        await session.flush()
        result = await _purchase_order_out(session, order)
        await finish_command(session, current, request.branch_id, request, "ORDER_CREATED", digest, result, order.id)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Purchase order number already exists") from exc
    return result


@router.patch("/purchase-orders/{purchase_order_id}")
async def update_purchase_order(purchase_order_id: UUID, request: PurchaseOrderUpdate, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    order = (await session.execute(select(PurchaseOrder).where(
        PurchaseOrder.id == purchase_order_id, PurchaseOrder.organization_id == current.organization_id,
    ).with_for_update())).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    await ensure_branch_permission(session, current, "PURCHASE_ORDER_UPDATE", order.branch_id)
    check_version(order, request.expected_updated_at)
    if order.status != "ORDERED":
        raise HTTPException(status_code=409, detail="Only an unreceived purchase order can be edited")
    existing_lines = (await session.execute(select(PurchaseOrderLine).where(
        PurchaseOrderLine.purchase_order_id == order.id,
        PurchaseOrderLine.organization_id == current.organization_id,
    ).with_for_update())).scalars().all()
    if any(line.received_quantity > 0 for line in existing_lines):
        raise HTTPException(status_code=409, detail="A purchase order with received quantities cannot be edited")

    values = request.model_dump(exclude_unset=True, exclude={"expected_updated_at"})
    supplier_id = values.get("supplier_id", order.supplier_id)
    supplier = None
    if "supplier_id" in values and supplier_id != order.supplier_id:
        supplier = (await session.execute(select(Supplier).where(
            Supplier.id == supplier_id, Supplier.organization_id == current.organization_id, Supplier.status == "ACTIVE",
        ))).scalar_one_or_none()
        if supplier is None:
            raise HTTPException(status_code=422, detail="Active supplier not found")
    if "lines" in values:
        product_ids = [line["product_id"] for line in values["lines"]]
        existing_product_ids = {line.product_id for line in existing_lines}
        active_products = (await session.execute(select(Product.id).where(
            Product.id.in_(product_ids), Product.organization_id == current.organization_id, Product.status == "ACTIVE",
        ))).scalars().all()
        if not set(product_ids).issubset(existing_product_ids | set(active_products)):
            raise HTTPException(status_code=422, detail="One or more products are inactive or unavailable")
        for line in existing_lines:
            await session.delete(line)
        await session.flush()
        for line in values["lines"]:
            session.add(PurchaseOrderLine(
                id=uuid4(), organization_id=current.organization_id, purchase_order_id=order.id,
                product_id=line["product_id"], ordered_quantity=line["ordered_quantity"], received_quantity=Decimal("0"),
            ))
    if supplier is not None:
        order.supplier_id = supplier.id
        order.supplier_name_snapshot = supplier.name
    if values.get("order_number") is not None:
        order.order_number = values["order_number"].upper()
    order.updated_at = func.clock_timestamp()
    audit(session, current, order.branch_id, "ORDER_UPDATED", order.id)
    try:
        await session.commit()
        await session.refresh(order)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Purchase order number already exists") from exc
    return await _purchase_order_out(session, order)


@router.post("/purchase-orders/{purchase_order_id}/cancel")
async def cancel_purchase_order(purchase_order_id: UUID, request: OrderCloseInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    order = (await session.execute(select(PurchaseOrder).where(PurchaseOrder.id == purchase_order_id,
        PurchaseOrder.organization_id == current.organization_id))).scalar_one_or_none()
    if order is None:
        raise HTTPException(404, "Purchase order not found")
    await ensure_branch_permission(session, current, "PURCHASE_ORDER_CANCEL", order.branch_id)
    digest, replay = await begin_command(session, current, order.branch_id, request, "ORDER_CLOSED", order.id)
    if replay is not None:
        return replay
    await session.refresh(order, with_for_update=True)
    check_version(order, request.expected_updated_at)
    if order.status not in {"ORDERED", "PARTIALLY_RECEIVED"}:
        raise HTTPException(409, "Only an open purchase order can be closed.")
    order.status = "CLOSED" if order.status == "PARTIALLY_RECEIVED" else "CANCELLED"
    order.close_reason = request.reason
    order.updated_at = func.clock_timestamp()
    result = {"id": str(order.id), "status": order.status}
    return await finish_command(session, current, order.branch_id, request, "ORDER_CLOSED", digest, result, order.id)


@router.post("/purchase-orders/{purchase_order_id}/receipts", status_code=status.HTTP_201_CREATED)
async def receive_purchase_order(purchase_order_id: UUID, request: GoodsReceiptInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    order = (await session.execute(select(PurchaseOrder).where(
        PurchaseOrder.id == purchase_order_id, PurchaseOrder.organization_id == current.organization_id,
    ))).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    await ensure_branch_permission(session, current, "PURCHASE_ORDER_RECEIVE", order.branch_id)
    digest, replay = await begin_command(session, current, order.branch_id, request, "GOODS_RECEIVED", order.id)
    if replay is not None:
        return replay
    await session.refresh(order, with_for_update=True)
    lock_key = request.idempotency_key.int & ((1 << 63) - 1)
    await session.execute(select(func.pg_advisory_xact_lock(lock_key)))
    existing = (await session.execute(select(GoodsReceipt).where(
        GoodsReceipt.organization_id == current.organization_id,
        GoodsReceipt.idempotency_key == request.idempotency_key,
    ))).scalar_one_or_none()
    if existing is not None:
        existing_lines = (await session.execute(select(GoodsReceiptLine.purchase_order_line_id, GoodsReceiptLine.quantity).where(
            GoodsReceiptLine.receipt_id == existing.id, GoodsReceiptLine.organization_id == current.organization_id,
        ))).all()
        existing_payload = {line_id: quantity for line_id, quantity in existing_lines}
        requested_payload = {line.purchase_order_line_id: line.quantity for line in request.lines}
        same_request = existing.purchase_order_id == purchase_order_id and existing.receipt_number == request.receipt_number and existing_payload == requested_payload
        replay_id = existing.id
        await session.rollback()
        if not same_request:
            raise HTTPException(status_code=409, detail="Idempotency key was already used for a different goods receipt")
        return {"id": str(replay_id), "idempotent_replay": True}

    if order.status in {"RECEIVED", "CANCELLED", "CLOSED"}:
        raise HTTPException(status_code=409, detail=f"Purchase order is {order.status.lower()}")

    line_ids = [line.purchase_order_line_id for line in request.lines]
    po_lines = (await session.execute(select(PurchaseOrderLine).where(
        PurchaseOrderLine.purchase_order_id == order.id, PurchaseOrderLine.organization_id == current.organization_id,
        PurchaseOrderLine.id.in_(line_ids),
    ).order_by(PurchaseOrderLine.product_id).with_for_update())).scalars().all()
    by_id = {line.id: line for line in po_lines}
    if len(by_id) != len(line_ids):
        raise HTTPException(status_code=422, detail="Receipt contains a line not present on this purchase order")
    requested = {line.purchase_order_line_id: line.quantity for line in request.lines}
    for line_id, quantity in requested.items():
        if by_id[line_id].received_quantity + quantity > by_id[line_id].ordered_quantity:
            raise HTTPException(status_code=409, detail="Receipt quantity exceeds the remaining ordered quantity")

    receipt_id = uuid4()
    receipt = GoodsReceipt(
        id=receipt_id, organization_id=current.organization_id, purchase_order_id=order.id,
        branch_id=order.branch_id, receipt_number=request.receipt_number,
        idempotency_key=request.idempotency_key, received_by_user_id=current.user_id,
    )
    session.add(receipt)
    await session.flush()
    balances: dict[UUID, BranchProductBalance] = {}
    product_lines = sorted((by_id[line_id] for line_id in requested), key=lambda line: line.product_id.hex)
    for line in product_lines:
        await session.execute(insert(BranchProductBalance).values(
            organization_id=current.organization_id, branch_id=order.branch_id,
            product_id=line.product_id, quantity_on_hand=Decimal("0"),
        ).on_conflict_do_nothing(constraint="uq_branch_product_balances_scope"))
        balances[line.product_id] = (await session.execute(select(BranchProductBalance).where(
            BranchProductBalance.organization_id == current.organization_id,
            BranchProductBalance.branch_id == order.branch_id,
            BranchProductBalance.product_id == line.product_id,
        ).with_for_update())).scalar_one()

    for line_id, quantity in requested.items():
        line = by_id[line_id]
        balance = balances[line.product_id]
        after = balance.quantity_on_hand + quantity
        checked_quantity(after)
        balance.quantity_on_hand = after
        line.received_quantity += quantity
        session.add(GoodsReceiptLine(
            id=uuid4(), organization_id=current.organization_id, receipt_id=receipt_id,
            purchase_order_id=order.id, purchase_order_line_id=line.id, quantity=quantity,
        ))
        session.add(InventoryMovement(
            organization_id=current.organization_id, branch_id=order.branch_id,
            product_id=line.product_id, movement_type="RECEIPT", quantity_delta=quantity,
            quantity_after=after, reason=f"Goods receipt for purchase order {order.order_number}",
            reference=f"RECEIPT:{receipt_id}",
            idempotency_key=uuid5(request.idempotency_key, f"goods-receipt:{line.id}"),
            actor_user_id=current.user_id,
        ))
    all_lines = (await session.execute(select(PurchaseOrderLine).where(
        PurchaseOrderLine.purchase_order_id == order.id, PurchaseOrderLine.organization_id == current.organization_id,
    ))).scalars().all()
    order.updated_at = func.clock_timestamp()
    fully_received = all(line.received_quantity == line.ordered_quantity for line in all_lines)
    order.status = "RECEIVED" if fully_received else "PARTIALLY_RECEIVED"
    result = {"id": str(receipt_id), "purchase_order_status": order.status, "idempotent_replay": False}
    try:
        await finish_command(session, current, order.branch_id, request, "GOODS_RECEIVED", digest, result, receipt_id)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A conflicting receipt was recorded; refresh and retry") from exc
    return result


@router.get("/purchase-orders/{purchase_order_id}/returns")
async def list_supplier_returns(purchase_order_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    order = (await session.execute(select(PurchaseOrder).where(
        PurchaseOrder.id == purchase_order_id, PurchaseOrder.organization_id == current.organization_id,
    ))).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    await ensure_branch_permission(session, current, "SUPPLIER_RETURN_VIEW", order.branch_id)
    returns = (await session.execute(select(SupplierReturn).where(
        SupplierReturn.purchase_order_id == order.id, SupplierReturn.organization_id == current.organization_id,
    ).order_by(SupplierReturn.returned_at.desc()))).scalars().all()
    results = []
    for supplier_return in returns:
        lines = (await session.execute(select(SupplierReturnLine, Product.name).join(
            PurchaseOrderLine, (PurchaseOrderLine.id == SupplierReturnLine.purchase_order_line_id) &
            (PurchaseOrderLine.purchase_order_id == SupplierReturnLine.purchase_order_id) &
            (PurchaseOrderLine.organization_id == SupplierReturnLine.organization_id),
        ).join(Product, (Product.id == PurchaseOrderLine.product_id) & (Product.organization_id == PurchaseOrderLine.organization_id)).where(
            SupplierReturnLine.return_id == supplier_return.id,
            SupplierReturnLine.organization_id == current.organization_id,
        ))).all()
        results.append({
            "id": str(supplier_return.id), "return_number": supplier_return.return_number,
            "reason": supplier_return.reason, "returned_at": supplier_return.returned_at.isoformat(),
            "lines": [{"purchase_order_line_id": str(line.purchase_order_line_id), "product_name": name, "quantity": str(line.quantity)} for line, name in lines],
        })
    return results


@router.get("/supplier-returns")
async def list_branch_supplier_returns(branch_id: UUID, limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0), current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "SUPPLIER_RETURN_VIEW", branch_id)
    rows = (await session.execute(select(
        SupplierReturn, PurchaseOrder.order_number, PurchaseOrder.supplier_name_snapshot,
    ).join(
        PurchaseOrder, (PurchaseOrder.id == SupplierReturn.purchase_order_id) &
        (PurchaseOrder.organization_id == SupplierReturn.organization_id),
    ).where(
        SupplierReturn.organization_id == current.organization_id,
        SupplierReturn.branch_id == branch_id,
    ).order_by(SupplierReturn.returned_at.desc(), SupplierReturn.id).offset(offset).limit(limit))).all()
    return_ids = [row.id for row, _, _ in rows]
    line_rows = []
    if return_ids:
        line_rows = (await session.execute(select(
            SupplierReturnLine.return_id, SupplierReturnLine.purchase_order_line_id,
            SupplierReturnLine.quantity, Product.name,
        ).join(
            PurchaseOrderLine, (PurchaseOrderLine.id == SupplierReturnLine.purchase_order_line_id) &
            (PurchaseOrderLine.purchase_order_id == SupplierReturnLine.purchase_order_id) &
            (PurchaseOrderLine.organization_id == SupplierReturnLine.organization_id),
        ).join(
            Product, (Product.id == PurchaseOrderLine.product_id) &
            (Product.organization_id == PurchaseOrderLine.organization_id),
        ).where(
            SupplierReturnLine.return_id.in_(return_ids),
            SupplierReturnLine.organization_id == current.organization_id,
        ))).all()
    lines_by_return: dict[UUID, list[dict]] = {}
    for return_id, line_id, quantity, product_name in line_rows:
        lines_by_return.setdefault(return_id, []).append({
            "purchase_order_line_id": str(line_id), "product_name": product_name, "quantity": str(quantity),
        })
    return [{
        "id": str(row.id), "branch_id": str(row.branch_id), "return_number": row.return_number,
        "purchase_order_id": str(row.purchase_order_id), "order_number": order_number,
        "supplier_name": supplier_name, "reason": row.reason, "returned_at": row.returned_at.isoformat(),
        "lines": lines_by_return.get(row.id, []),
    } for row, order_number, supplier_name in rows]


@router.post("/purchase-orders/{purchase_order_id}/returns", status_code=status.HTTP_201_CREATED)
async def create_supplier_return(purchase_order_id: UUID, request: SupplierReturnInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    order = (await session.execute(select(PurchaseOrder).where(
        PurchaseOrder.id == purchase_order_id, PurchaseOrder.organization_id == current.organization_id,
    ))).scalar_one_or_none()
    if order is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    await ensure_branch_permission(session, current, "SUPPLIER_RETURN_CREATE", order.branch_id)
    digest, replay = await begin_command(session, current, order.branch_id, request, "SUPPLIER_RETURNED", order.id)
    if replay is not None:
        return replay
    await session.refresh(order, with_for_update=True)

    lock_key = request.idempotency_key.int & ((1 << 63) - 1)
    await session.execute(select(func.pg_advisory_xact_lock(lock_key)))
    existing = (await session.execute(select(SupplierReturn).where(
        SupplierReturn.organization_id == current.organization_id,
        SupplierReturn.idempotency_key == request.idempotency_key,
    ))).scalar_one_or_none()
    requested = {line.purchase_order_line_id: line.quantity for line in request.lines}
    if existing is not None:
        old_lines = (await session.execute(select(SupplierReturnLine.purchase_order_line_id, SupplierReturnLine.quantity).where(
            SupplierReturnLine.return_id == existing.id, SupplierReturnLine.organization_id == current.organization_id,
        ))).all()
        same_payload = (
            existing.purchase_order_id == order.id and existing.return_number == request.return_number.upper() and
            existing.reason == request.reason and {line_id: qty for line_id, qty in old_lines} == requested
        )
        existing_id = existing.id
        await session.rollback()
        if not same_payload:
            raise HTTPException(status_code=409, detail="Idempotency key was already used for a different supplier return")
        return {"id": str(existing_id), "idempotent_replay": True}

    line_ids = list(requested)
    po_lines = (await session.execute(select(PurchaseOrderLine).where(
        PurchaseOrderLine.purchase_order_id == order.id,
        PurchaseOrderLine.organization_id == current.organization_id,
        PurchaseOrderLine.id.in_(line_ids),
    ).order_by(PurchaseOrderLine.product_id).with_for_update())).scalars().all()
    by_id = {line.id: line for line in po_lines}
    if len(by_id) != len(line_ids):
        raise HTTPException(status_code=422, detail="Return contains a line not present on this purchase order")
    prior_returns = (await session.execute(select(
        SupplierReturnLine.purchase_order_line_id, func.sum(SupplierReturnLine.quantity),
    ).where(
        SupplierReturnLine.purchase_order_id == order.id,
        SupplierReturnLine.organization_id == current.organization_id,
    ).group_by(SupplierReturnLine.purchase_order_line_id))).all()
    returned_by_line = {line_id: quantity for line_id, quantity in prior_returns}
    for line_id, quantity in requested.items():
        received = by_id[line_id].received_quantity
        if received <= 0 or returned_by_line.get(line_id, Decimal("0")) + quantity > received:
            raise HTTPException(status_code=409, detail="Return quantity exceeds the quantity received for a purchase order line")

    balances: dict[UUID, BranchProductBalance] = {}
    for line in sorted(po_lines, key=lambda item: item.product_id.hex):
        balance = (await session.execute(select(BranchProductBalance).where(
            BranchProductBalance.organization_id == current.organization_id,
            BranchProductBalance.branch_id == order.branch_id,
            BranchProductBalance.product_id == line.product_id,
        ).with_for_update())).scalar_one_or_none()
        if balance is None:
            raise HTTPException(status_code=409, detail="Branch stock balance is unavailable for a return")
        balances[line.product_id] = balance
    for line_id, quantity in requested.items():
        if balances[by_id[line_id].product_id].quantity_on_hand < quantity:
            raise HTTPException(status_code=409, detail="Current branch stock is lower than the requested return quantity")

    return_id = uuid4()
    supplier_return = SupplierReturn(
        id=return_id, organization_id=current.organization_id, purchase_order_id=order.id,
        branch_id=order.branch_id, return_number=request.return_number.upper(), reason=request.reason,
        idempotency_key=request.idempotency_key, returned_by_user_id=current.user_id,
    )
    session.add(supplier_return)
    await session.flush()
    for line_id, quantity in requested.items():
        line = by_id[line_id]
        balance = balances[line.product_id]
        after = balance.quantity_on_hand - quantity
        checked_quantity(after)
        balance.quantity_on_hand = after
        session.add(SupplierReturnLine(
            id=uuid4(), organization_id=current.organization_id, return_id=return_id,
            purchase_order_id=order.id, purchase_order_line_id=line.id, quantity=quantity,
        ))
        session.add(InventoryMovement(
            organization_id=current.organization_id, branch_id=order.branch_id, product_id=line.product_id,
            movement_type="SUPPLIER_RETURN", quantity_delta=-quantity, quantity_after=after,
            reason=f"Supplier return: {request.reason}"[:250], reference=f"SUPPLIER_RETURN:{return_id}",
            idempotency_key=uuid5(request.idempotency_key, f"supplier-return:{line.id}"), actor_user_id=current.user_id,
        ))
    result = {"id": str(return_id), "idempotent_replay": False}
    try:
        await finish_command(session, current, order.branch_id, request, "SUPPLIER_RETURNED", digest, result, return_id)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A conflicting supplier return was recorded; refresh and retry") from exc
    return result

@router.get("/purchase-orders/{purchase_order_id}/receipts")
async def purchase_order_receipts(purchase_order_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    order = await session.scalar(select(PurchaseOrder).where(
        PurchaseOrder.id == purchase_order_id, PurchaseOrder.organization_id == current.organization_id))
    if order is None:
        raise HTTPException(404, "Purchase order not found")
    await ensure_branch_permission(session, current, "PURCHASE_ORDER_VIEW", order.branch_id)
    headers = (await session.scalars(select(GoodsReceipt).where(
        GoodsReceipt.purchase_order_id == order.id, GoodsReceipt.organization_id == current.organization_id)
        .order_by(GoodsReceipt.received_at, GoodsReceipt.id))).all()
    lines = (await session.execute(select(GoodsReceiptLine.receipt_id, GoodsReceiptLine.purchase_order_line_id,
        GoodsReceiptLine.quantity, Product.name).join(PurchaseOrderLine,
            (PurchaseOrderLine.id == GoodsReceiptLine.purchase_order_line_id) &
            (PurchaseOrderLine.organization_id == GoodsReceiptLine.organization_id))
        .join(Product, (Product.id == PurchaseOrderLine.product_id) & (Product.organization_id == PurchaseOrderLine.organization_id))
        .where(GoodsReceiptLine.organization_id == current.organization_id, GoodsReceiptLine.purchase_order_id == order.id))).all()
    by_header = {}
    for rid, lid, quantity, name in lines:
        by_header.setdefault(rid, []).append({"purchase_order_line_id":str(lid),"product_name":name,"quantity":str(quantity)})
    return [{"id":str(row.id),"receipt_number":row.receipt_number,"received_at":row.received_at.isoformat(),
        "lines":by_header.get(row.id,[])} for row in headers]
