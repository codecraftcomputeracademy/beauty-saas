from decimal import Decimal
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import get_current_user_context, get_db_session, require_permission
from app.modules.inventory.models import BranchProductBalance, BranchProductPrice, InventoryCount, InventoryCountSession, InventoryMovement, InventoryTransfer, Product, ProductCategory
from app.modules.organization.models.branch import Branch
from app.modules.authorization.branch_permissions import accessible_branch_ids, ensure_branch_permission

from app.modules.inventory.services.commands import begin_command, finish_command, checked_quantity, check_revision, lock_command, PERMISSIONS, audit
from app.modules.inventory.models.command import InventoryCommand

router = APIRouter(prefix="/inventory", tags=["Inventory & Products"])


class CategoryInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    category_code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=120)


class ProductInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    product_code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=180)
    product_type: str = Field(default="RETAIL", pattern="^(RETAIL|BACKBAR)$")
    unit_of_measure: str = Field(default="EA", min_length=1, max_length=20)
    category_id: UUID | None = None
    barcode: str | None = Field(default=None, max_length=100)
    reorder_level: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=3)


class StockAdjustmentInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    branch_id: UUID
    product_id: UUID
    quantity_delta: Decimal = Field(max_digits=14, decimal_places=3)
    reason: str = Field(min_length=1, max_length=250)
    reference: str | None = Field(default=None, max_length=100)
    idempotency_key: UUID

    @field_validator("quantity_delta")
    @classmethod
    def nonzero_delta(cls, value: Decimal) -> Decimal:
        if value == 0:
            raise ValueError("quantity_delta cannot be zero")
        return value

    @field_validator("reason")
    @classmethod
    def nonblank_reason(cls, value: str) -> str:
        if not value:
            raise ValueError("reason is required")
        return value


class StockTransferInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    source_branch_id: UUID
    destination_branch_id: UUID
    product_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=14, decimal_places=3)
    reason: str = Field(min_length=1, max_length=250)
    reference: str | None = Field(default=None, max_length=100)
    idempotency_key: UUID

    @field_validator("reason")
    @classmethod
    def nonblank_reason(cls, value: str) -> str:
        if not value:
            raise ValueError("reason is required")
        return value


class StockCountInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    branch_id: UUID
    product_id: UUID
    expected_revision: int = Field(ge=0)
    quantity_counted: Decimal = Field(ge=0, max_digits=14, decimal_places=3)
    reason: str = Field(min_length=1, max_length=250)
    reference: str | None = Field(default=None, max_length=100)
    idempotency_key: UUID

    @field_validator("reason")
    @classmethod
    def nonblank_reason(cls, value: str) -> str:
        if not value:
            raise ValueError("reason is required")
        return value


class StockCountSessionLineInput(BaseModel):
    product_id: UUID
    expected_revision: int = Field(ge=0)
    quantity_counted: Decimal = Field(ge=0, max_digits=14, decimal_places=3)


class StockCountSessionInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    branch_id: UUID
    count_number: str = Field(min_length=1, max_length=50)
    reason: str = Field(min_length=1, max_length=250)
    reference: str | None = Field(default=None, max_length=100)
    idempotency_key: UUID
    lines: list[StockCountSessionLineInput] = Field(min_length=1, max_length=200)

    @field_validator("reason")
    @classmethod
    def nonblank_session_reason(cls, value: str) -> str:
        if not value:
            raise ValueError("reason is required")
        return value

    @field_validator("lines")
    @classmethod
    def unique_session_products(cls, value: list[StockCountSessionLineInput]) -> list[StockCountSessionLineInput]:
        ids = [line.product_id for line in value]
        if len(ids) != len(set(ids)):
            raise ValueError("Each product can appear only once in a stock count session")
        return value


class ProductPriceInput(BaseModel):
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


def _category_out(category: ProductCategory) -> dict:
    return {"id": str(category.id), "category_code": category.category_code, "name": category.name, "status": category.status}


def _product_out(product: Product, category_name: str | None = None) -> dict:
    return {
        "id": str(product.id), "product_code": product.product_code, "name": product.name,
        "product_type": product.product_type, "unit_of_measure": product.unit_of_measure,
        "category_id": str(product.category_id) if product.category_id else None,
        "category_name": category_name, "barcode": product.barcode,
        "reorder_level": str(product.reorder_level), "status": product.status,
    }


@router.get("/branches")
async def list_inventory_branches(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    codes = ("INVENTORY_VIEW", "INVENTORY_TRANSFER", "INVENTORY_ADJUST", "PURCHASE_ORDER_VIEW",
        "PURCHASE_ORDER_CREATE", "PURCHASE_ORDER_RECEIVE", "PURCHASE_ORDER_CANCEL", "PURCHASE_ORDER_UPDATE",
        "SUPPLIER_RETURN_VIEW", "SUPPLIER_RETURN_CREATE", "PRODUCT_PRICE_MANAGE")
    grants = {}
    for code in codes:
        for branch_id in await accessible_branch_ids(session, current, code):
            grants.setdefault(branch_id, []).append(code)
    rows = (await session.execute(select(Branch).where(Branch.organization_id == current.organization_id,
        Branch.id.in_(grants), Branch.status == "ACTIVE").order_by(Branch.name))).scalars().all() if grants else []
    return [{"id": str(b.id), "name": b.display_name or b.name, "currency_code": b.currency_code,
        "permission_codes": grants[b.id]} for b in rows]



@router.get("/categories", dependencies=[Depends(require_permission("PRODUCT_VIEW"))])
async def list_categories(current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    rows = (await session.execute(select(ProductCategory).where(ProductCategory.organization_id == current.organization_id).order_by(ProductCategory.name))).scalars().all()
    return [_category_out(row) for row in rows]


@router.post("/categories", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("PRODUCT_CREATE"))])
async def create_category(request: CategoryInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    item = ProductCategory(organization_id=current.organization_id, category_code=request.category_code.strip().upper(), name=request.name.strip())
    session.add(item)
    try:
        await session.flush()
        audit(session, current, None, "PRODUCT_CATEGORY_CREATED", item.id)
        await session.commit()
        await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Product category code already exists") from exc
    return _category_out(item)


@router.get("/products", dependencies=[Depends(require_permission("PRODUCT_VIEW"))])
async def list_products(q: str | None = Query(default=None, max_length=200), status_filter: str | None = Query(default="ACTIVE", alias="status", pattern="^(ACTIVE|INACTIVE|ALL)$"), offset: int = Query(default=0, ge=0), limit: int = Query(default=100, ge=1, le=500), current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    query = select(Product, ProductCategory.name).outerjoin(ProductCategory, (ProductCategory.id == Product.category_id) & (ProductCategory.organization_id == Product.organization_id)).where(Product.organization_id == current.organization_id)
    if status_filter != "ALL":
        query = query.where(Product.status == status_filter)
    if q:
        query = query.where(or_(Product.product_code.icontains(q.strip(), autoescape=True),
            Product.name.icontains(q.strip(), autoescape=True), Product.barcode.icontains(q.strip(), autoescape=True)))
    rows = (await session.execute(query.order_by(Product.name, Product.id).offset(offset).limit(limit))).all()
    return [_product_out(product, category_name) for product, category_name in rows]


@router.post("/products", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_permission("PRODUCT_CREATE"))])
async def create_product(request: ProductInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    category_name = None
    if request.category_id is not None:
        category = (await session.execute(select(ProductCategory).where(ProductCategory.id == request.category_id, ProductCategory.organization_id == current.organization_id, ProductCategory.status == "ACTIVE"))).scalar_one_or_none()
        if category is None:
            raise HTTPException(status_code=422, detail="Product category is inactive or unavailable")
        category_name = category.name
    item = Product(
        organization_id=current.organization_id,
        category_id=request.category_id,
        product_code=request.product_code.strip().upper(),
        name=request.name.strip(),
        product_type=request.product_type,
        unit_of_measure=request.unit_of_measure.strip().upper(),
        barcode=(request.barcode or "").strip() or None,
        reorder_level=request.reorder_level,
        status="ACTIVE",
    )
    session.add(item)
    try:
        await session.flush()
        audit(session, current, None, "PRODUCT_CREATED", item.id)
        await session.commit()
        await session.refresh(item)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Product code or barcode already exists") from exc
    return _product_out(item, category_name)


@router.get("/branch-prices")
async def list_branch_product_prices(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "PRODUCT_PRICE_MANAGE", branch_id)
    rows = (await session.execute(
        select(Product, BranchProductPrice).outerjoin(
            BranchProductPrice,
            (BranchProductPrice.product_id == Product.id)
            & (BranchProductPrice.organization_id == Product.organization_id)
            & (BranchProductPrice.branch_id == branch_id),
        ).where(Product.organization_id == current.organization_id, Product.product_type == "RETAIL", Product.status == "ACTIVE").order_by(Product.name)
    )).all()
    return [{"product_id": str(product.id), "product_code": product.product_code, "product_name": product.name,
             "unit_of_measure": product.unit_of_measure, "price": str(price.price) if price else None,
             "status": price.status if price else "UNPRICED"} for product, price in rows]


@router.put("/branch-prices/{product_id}")
async def set_branch_product_price(product_id: UUID, request: ProductPriceInput, branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "PRODUCT_PRICE_MANAGE", branch_id)
    branch = (await session.execute(select(Branch).where(Branch.id == branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))).scalar_one_or_none()
    product = (await session.execute(select(Product).where(Product.id == product_id, Product.organization_id == current.organization_id, Product.product_type == "RETAIL", Product.status == "ACTIVE"))).scalar_one_or_none()
    if branch is None or product is None:
        raise HTTPException(status_code=404, detail="Active branch or retail product not found")
    await session.execute(insert(BranchProductPrice).values(
        organization_id=current.organization_id, branch_id=branch_id, product_id=product_id,
        price=request.price, status="ACTIVE",
    ).on_conflict_do_update(
        constraint="uq_branch_product_prices_scope",
        set_={"price": request.price, "status": "ACTIVE", "updated_at": func.now()},
    ))
    audit(session, current, branch_id, "PRODUCT_PRICE_CHANGED", product_id)
    await session.commit()
    return {"branch_id": str(branch_id), "product_id": str(product_id), "price": str(request.price), "status": "ACTIVE"}


@router.get("/stock")
async def list_stock(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "INVENTORY_VIEW", branch_id)
    branch = (await session.execute(select(Branch).where(Branch.id == branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))).scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Active branch not found")
    rows = await session.execute(
        select(Product, ProductCategory.name, func.coalesce(BranchProductBalance.quantity_on_hand, 0), func.coalesce(BranchProductBalance.revision, 0))
        .outerjoin(ProductCategory, (ProductCategory.id == Product.category_id) & (ProductCategory.organization_id == Product.organization_id))
        .outerjoin(BranchProductBalance, (BranchProductBalance.product_id == Product.id) & (BranchProductBalance.organization_id == Product.organization_id) & (BranchProductBalance.branch_id == branch_id))
        .where(Product.organization_id == current.organization_id, Product.status == "ACTIVE")
        .order_by(Product.name)
    )
    return {"branch_id": str(branch.id), "branch_name": branch.display_name or branch.name, "items": [{**_product_out(product, category_name), "quantity_on_hand": str(quantity), "revision": revision} for product, category_name, quantity, revision in rows.all()]}


@router.get("/alerts/low-stock")
async def list_low_stock_alerts(branch_id: UUID, offset: int = Query(default=0, ge=0), limit: int = Query(default=100, ge=1, le=500), current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "INVENTORY_VIEW", branch_id)
    branch = (await session.execute(select(Branch).where(
        Branch.id == branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE",
    ))).scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Active branch not found")
    quantity = func.coalesce(BranchProductBalance.quantity_on_hand, 0)
    rows = (await session.execute(
        select(Product, quantity)
        .outerjoin(BranchProductBalance, (BranchProductBalance.product_id == Product.id) & (BranchProductBalance.organization_id == Product.organization_id) & (BranchProductBalance.branch_id == branch_id))
        .where(
            Product.organization_id == current.organization_id, Product.status == "ACTIVE",
            or_(quantity <= 0, (Product.reorder_level > 0) & (quantity <= Product.reorder_level)),
        ).order_by(quantity, Product.name, Product.id).offset(offset).limit(limit)
    )).all()
    return [{"branch_id": str(branch.id), "branch_name": branch.display_name or branch.name,
             "product_id": str(product.id), "product_code": product.product_code, "product_name": product.name,
             "unit_of_measure": product.unit_of_measure, "quantity_on_hand": str(on_hand),
             "reorder_level": str(product.reorder_level),
             "suggested_restock_quantity": str(max(product.reorder_level - on_hand, Decimal("1")))} for product, on_hand in rows]


@router.get("/stock/movements")
async def list_movements(branch_id: UUID, product_id: UUID | None = None, limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0), current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "INVENTORY_VIEW", branch_id)
    query = select(InventoryMovement).where(InventoryMovement.organization_id == current.organization_id, InventoryMovement.branch_id == branch_id)
    if product_id is not None:
        query = query.where(InventoryMovement.product_id == product_id)
    rows = (await session.execute(query.order_by(InventoryMovement.created_at.desc(), InventoryMovement.id).offset(offset).limit(limit))).scalars().all()
    return [{"id": str(row.id), "branch_id": str(row.branch_id), "product_id": str(row.product_id), "movement_type": row.movement_type, "quantity_delta": str(row.quantity_delta), "quantity_after": str(row.quantity_after), "reason": row.reason, "reference": row.reference, "idempotency_key": str(row.idempotency_key), "created_at": row.created_at.isoformat()} for row in rows]


@router.post("/stock/adjustments", status_code=status.HTTP_201_CREATED)
async def adjust_stock(request: StockAdjustmentInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "INVENTORY_ADJUST", request.branch_id)
    digest, replay = await begin_command(session, current, request.branch_id, request, "STOCK_ADJUSTED", request.product_id)
    if replay is not None:
        return replay
    branch = (await session.execute(select(Branch).where(Branch.id == request.branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE"))).scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Active branch not found")
    product = (await session.execute(select(Product).where(Product.id == request.product_id, Product.organization_id == current.organization_id, Product.status == "ACTIVE"))).scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="Active product not found")

    # Serialize retries by key even if they target different branch/product
    # balance rows. The unique constraint remains the final safety net.
    lock_key = request.idempotency_key.int & ((1 << 63) - 1)
    await session.execute(select(func.pg_advisory_xact_lock(lock_key)))
    existing = (await session.execute(select(InventoryMovement).where(InventoryMovement.organization_id == current.organization_id, InventoryMovement.idempotency_key == request.idempotency_key))).scalar_one_or_none()
    if existing is not None:
        same_request = (existing.movement_type == "ADJUSTMENT" and existing.branch_id == request.branch_id and existing.product_id == request.product_id and existing.quantity_delta == request.quantity_delta and existing.reason == request.reason.strip() and existing.reference == ((request.reference or "").strip() or None))
        replay = {"id": str(existing.id), "quantity_delta": str(existing.quantity_delta), "quantity_after": str(existing.quantity_after), "idempotent_replay": True}
        await session.rollback()
        if not same_request:
            raise HTTPException(status_code=409, detail="Idempotency key was already used for a different stock adjustment")
        return replay

    await session.execute(
        insert(BranchProductBalance)
        .values(organization_id=current.organization_id, branch_id=request.branch_id, product_id=request.product_id, quantity_on_hand=Decimal("0"))
        .on_conflict_do_nothing(constraint="uq_branch_product_balances_scope")
    )
    balance = (await session.execute(select(BranchProductBalance).where(BranchProductBalance.organization_id == current.organization_id, BranchProductBalance.branch_id == request.branch_id, BranchProductBalance.product_id == request.product_id).with_for_update())).scalar_one()

    # Recheck after acquiring the balance row: concurrent retries with the same
    # key may have waited here after both observed no prior movement.
    existing = (await session.execute(select(InventoryMovement).where(InventoryMovement.organization_id == current.organization_id, InventoryMovement.idempotency_key == request.idempotency_key))).scalar_one_or_none()
    if existing is not None:
        same_request = (existing.movement_type == "ADJUSTMENT" and existing.branch_id == request.branch_id and existing.product_id == request.product_id and existing.quantity_delta == request.quantity_delta and existing.reason == request.reason.strip() and existing.reference == ((request.reference or "").strip() or None))
        replay = {"id": str(existing.id), "quantity_delta": str(existing.quantity_delta), "quantity_after": str(existing.quantity_after), "idempotent_replay": True}
        await session.rollback()
        if not same_request:
            raise HTTPException(status_code=409, detail="Idempotency key was already used for a different stock adjustment")
        return replay

    new_quantity = balance.quantity_on_hand + request.quantity_delta
    if new_quantity < 0:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Stock adjustment cannot make on-hand quantity negative")
    checked_quantity(new_quantity)
    movement = InventoryMovement(
        id=uuid4(),
        organization_id=current.organization_id,
        branch_id=request.branch_id,
        product_id=request.product_id,
        movement_type="ADJUSTMENT",
        quantity_delta=request.quantity_delta,
        quantity_after=new_quantity,
        reason=request.reason.strip(),
        reference=(request.reference or "").strip() or None,
        idempotency_key=request.idempotency_key,
        actor_user_id=current.user_id,
    )
    balance.quantity_on_hand = new_quantity
    session.add(movement)
    result = {"id": str(movement.id), "quantity_delta": str(movement.quantity_delta), "quantity_after": str(movement.quantity_after), "idempotent_replay": False}
    try:
        await finish_command(session, current, request.branch_id, request, "STOCK_ADJUSTED", digest, result, movement.id)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A conflicting stock adjustment was recorded; refresh and retry") from exc
    return result


@router.get("/transfers")
async def list_transfers(branch_id: UUID, limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0), current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "INVENTORY_VIEW", branch_id)
    rows = (await session.execute(
        select(InventoryTransfer).where(
            InventoryTransfer.organization_id == current.organization_id,
            or_(InventoryTransfer.source_branch_id == branch_id, InventoryTransfer.destination_branch_id == branch_id),
        ).order_by(InventoryTransfer.created_at.desc(), InventoryTransfer.id).offset(offset).limit(limit)
    )).scalars().all()
    return [{
        "id": str(row.id), "source_branch_id": str(row.source_branch_id),
        "destination_branch_id": str(row.destination_branch_id), "product_id": str(row.product_id),
        "quantity": str(row.quantity), "reason": row.reason, "reference": row.reference,
        "created_at": row.created_at.isoformat(),
    } for row in rows]


@router.post("/transfers", status_code=status.HTTP_201_CREATED)
async def transfer_stock(request: StockTransferInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    if request.source_branch_id == request.destination_branch_id:
        raise HTTPException(status_code=422, detail="Source and destination branches must differ")
    await ensure_branch_permission(session, current, "INVENTORY_TRANSFER", request.source_branch_id)
    await ensure_branch_permission(session, current, "INVENTORY_TRANSFER", request.destination_branch_id)
    digest, replay = await begin_command(session, current, request.source_branch_id, request, "STOCK_TRANSFERRED", request.product_id)
    if replay is not None:
        return replay
    branch_ids = sorted((request.source_branch_id, request.destination_branch_id), key=lambda item: item.hex)
    branches = (await session.execute(select(Branch).where(
        Branch.id.in_(branch_ids), Branch.organization_id == current.organization_id, Branch.status == "ACTIVE",
    ))).scalars().all()
    if len(branches) != 2:
        raise HTTPException(status_code=404, detail="Both branches must be active in this organization")
    product = (await session.execute(select(Product).where(
        Product.id == request.product_id, Product.organization_id == current.organization_id, Product.status == "ACTIVE",
    ))).scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="Active product not found")

    lock_key = request.idempotency_key.int & ((1 << 63) - 1)
    await session.execute(select(func.pg_advisory_xact_lock(lock_key)))
    existing = (await session.execute(select(InventoryTransfer).where(
        InventoryTransfer.organization_id == current.organization_id,
        InventoryTransfer.idempotency_key == request.idempotency_key,
    ))).scalar_one_or_none()
    if existing is not None:
        same_request = (
            existing.source_branch_id == request.source_branch_id
            and existing.destination_branch_id == request.destination_branch_id
            and existing.product_id == request.product_id
            and existing.quantity == request.quantity
            and existing.reason == request.reason
            and existing.reference == ((request.reference or "").strip() or None)
        )
        existing_id = existing.id
        await session.rollback()
        if not same_request:
            raise HTTPException(status_code=409, detail="Idempotency key was already used for a different transfer")
        return {"id": str(existing_id), "idempotent_replay": True}

    balances: dict[UUID, BranchProductBalance] = {}
    for branch_id in branch_ids:
        await session.execute(insert(BranchProductBalance).values(
            organization_id=current.organization_id, branch_id=branch_id,
            product_id=request.product_id, quantity_on_hand=Decimal("0"),
        ).on_conflict_do_nothing(constraint="uq_branch_product_balances_scope"))
        balances[branch_id] = (await session.execute(select(BranchProductBalance).where(
            BranchProductBalance.organization_id == current.organization_id,
            BranchProductBalance.branch_id == branch_id,
            BranchProductBalance.product_id == request.product_id,
        ).with_for_update())).scalar_one()

    source_balance = balances[request.source_branch_id]
    destination_balance = balances[request.destination_branch_id]
    if source_balance.quantity_on_hand < request.quantity:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Insufficient source stock for transfer")

    transfer = InventoryTransfer(
        id=uuid4(),
        organization_id=current.organization_id,
        source_branch_id=request.source_branch_id,
        destination_branch_id=request.destination_branch_id,
        product_id=request.product_id,
        quantity=request.quantity,
        reason=request.reason,
        reference=(request.reference or "").strip() or None,
        idempotency_key=request.idempotency_key,
        actor_user_id=current.user_id,
    )
    session.add(transfer)
    source_after = source_balance.quantity_on_hand - request.quantity
    destination_after = destination_balance.quantity_on_hand + request.quantity
    checked_quantity(destination_after)
    source_balance.quantity_on_hand = source_after
    destination_balance.quantity_on_hand = destination_after
    await session.flush()
    movement_reference = f"TRANSFER:{transfer.id}"
    session.add_all([
        InventoryMovement(
            organization_id=current.organization_id, branch_id=request.source_branch_id,
            product_id=request.product_id, movement_type="TRANSFER_OUT",
            quantity_delta=-request.quantity, quantity_after=source_after,
            reason=request.reason, reference=movement_reference,
            idempotency_key=uuid5(request.idempotency_key, "inventory-transfer-source"), actor_user_id=current.user_id,
        ),
        InventoryMovement(
            organization_id=current.organization_id, branch_id=request.destination_branch_id,
            product_id=request.product_id, movement_type="TRANSFER_IN",
            quantity_delta=request.quantity, quantity_after=destination_after,
            reason=request.reason, reference=movement_reference,
            idempotency_key=uuid5(request.idempotency_key, "inventory-transfer-destination"), actor_user_id=current.user_id,
        ),
    ])
    result = {"id": str(transfer.id), "source_quantity_after": str(source_after), "destination_quantity_after": str(destination_after), "idempotent_replay": False}
    try:
        await finish_command(session, current, request.source_branch_id, request, "STOCK_TRANSFERRED", digest, result, transfer.id)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A conflicting transfer was recorded; refresh and retry") from exc
    return result


@router.get("/stock/counts")
async def list_stock_counts(branch_id: UUID, limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0), current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "INVENTORY_VIEW", branch_id)
    rows = (await session.execute(
        select(InventoryCount).where(
            InventoryCount.organization_id == current.organization_id,
            InventoryCount.branch_id == branch_id,
        ).order_by(InventoryCount.created_at.desc(), InventoryCount.id).offset(offset).limit(limit)
    )).scalars().all()
    session_ids = {row.count_session_id for row in rows if row.count_session_id is not None}
    sessions = (await session.execute(select(InventoryCountSession).where(
        InventoryCountSession.organization_id == current.organization_id,
        InventoryCountSession.id.in_(session_ids),
    ))).scalars().all() if session_ids else []
    sessions_by_id = {row.id: row for row in sessions}
    return [{
        "id": str(row.id), "branch_id": str(row.branch_id), "product_id": str(row.product_id),
        "count_session_id": str(row.count_session_id) if row.count_session_id else None,
        "count_number": sessions_by_id[row.count_session_id].count_number if row.count_session_id in sessions_by_id else None,
        "quantity_system": str(row.quantity_system), "quantity_counted": str(row.quantity_counted),
        "variance": str(row.variance), "reason": row.reason, "reference": row.reference,
        "created_at": row.created_at.isoformat(),
    } for row in rows]


@router.post("/stock/counts", status_code=status.HTTP_201_CREATED)
async def record_stock_count(request: StockCountInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "INVENTORY_ADJUST", request.branch_id)
    digest, replay = await begin_command(session, current, request.branch_id, request, "STOCK_COUNTED", request.product_id)
    if replay is not None:
        return replay
    branch = (await session.execute(select(Branch).where(
        Branch.id == request.branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE",
    ))).scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Active branch not found")
    product = (await session.execute(select(Product).where(
        Product.id == request.product_id, Product.organization_id == current.organization_id, Product.status == "ACTIVE",
    ))).scalar_one_or_none()
    if product is None:
        raise HTTPException(status_code=404, detail="Active product not found")

    lock_key = request.idempotency_key.int & ((1 << 63) - 1)
    await session.execute(select(func.pg_advisory_xact_lock(lock_key)))
    existing = (await session.execute(select(InventoryCount).where(
        InventoryCount.organization_id == current.organization_id,
        InventoryCount.idempotency_key == request.idempotency_key,
    ))).scalar_one_or_none()
    if existing is not None:
        same_request = (
            existing.branch_id == request.branch_id and existing.product_id == request.product_id
            and existing.quantity_counted == request.quantity_counted and existing.reason == request.reason
            and existing.reference == ((request.reference or "").strip() or None)
        )
        replay = {"id": str(existing.id), "quantity_system": str(existing.quantity_system), "quantity_counted": str(existing.quantity_counted), "variance": str(existing.variance), "idempotent_replay": True}
        await session.rollback()
        if not same_request:
            raise HTTPException(status_code=409, detail="Idempotency key was already used for a different stock count")
        return replay

    await session.execute(insert(BranchProductBalance).values(
        organization_id=current.organization_id, branch_id=request.branch_id,
        product_id=request.product_id, quantity_on_hand=Decimal("0"),
    ).on_conflict_do_nothing(constraint="uq_branch_product_balances_scope"))
    balance = (await session.execute(select(BranchProductBalance).where(
        BranchProductBalance.organization_id == current.organization_id,
        BranchProductBalance.branch_id == request.branch_id,
        BranchProductBalance.product_id == request.product_id,
    ).with_for_update())).scalar_one()
    check_revision(balance, request.expected_revision)
    quantity_system = balance.quantity_on_hand
    variance = request.quantity_counted - quantity_system
    count = InventoryCount(
        id=uuid4(), organization_id=current.organization_id,
        branch_id=request.branch_id, product_id=request.product_id,
        quantity_system=quantity_system, quantity_counted=request.quantity_counted,
        variance=variance, reason=request.reason,
        reference=(request.reference or "").strip() or None,
        idempotency_key=request.idempotency_key, actor_user_id=current.user_id,
    )
    session.add(count)
    if variance != 0:
        balance.quantity_on_hand = request.quantity_counted
        session.add(InventoryMovement(
            organization_id=current.organization_id, branch_id=request.branch_id,
            product_id=request.product_id, movement_type="COUNT_ADJUSTMENT",
            quantity_delta=variance, quantity_after=request.quantity_counted,
            reason=request.reason, reference=f"COUNT:{count.id}",
            idempotency_key=uuid5(request.idempotency_key, "inventory-count-variance"),
            actor_user_id=current.user_id,
        ))
    result = {"id": str(count.id), "quantity_system": str(quantity_system), "quantity_counted": str(request.quantity_counted), "variance": str(variance), "idempotent_replay": False}
    try:
        await finish_command(session, current, request.branch_id, request, "STOCK_COUNTED", digest, result, count.id)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A conflicting stock count was recorded; refresh and retry") from exc
    return result


@router.post("/stock/count-sessions", status_code=status.HTTP_201_CREATED)
async def record_stock_count_session(request: StockCountSessionInput, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "INVENTORY_ADJUST", request.branch_id)
    digest, replay = await begin_command(session, current, request.branch_id, request, "STOCK_COUNT_SESSION", request.branch_id)
    if replay is not None:
        return replay
    branch = (await session.execute(select(Branch).where(
        Branch.id == request.branch_id, Branch.organization_id == current.organization_id, Branch.status == "ACTIVE",
    ))).scalar_one_or_none()
    if branch is None:
        raise HTTPException(status_code=404, detail="Active branch not found")

    lock_key = request.idempotency_key.int & ((1 << 63) - 1)
    await session.execute(select(func.pg_advisory_xact_lock(lock_key)))
    existing = (await session.execute(select(InventoryCountSession).where(
        InventoryCountSession.organization_id == current.organization_id,
        InventoryCountSession.idempotency_key == request.idempotency_key,
    ))).scalar_one_or_none()
    requested = {line.product_id: line.quantity_counted for line in request.lines}
    if existing is not None:
        existing_rows = (await session.execute(select(InventoryCount.product_id, InventoryCount.quantity_counted, InventoryCount.variance).where(
            InventoryCount.count_session_id == existing.id,
            InventoryCount.organization_id == current.organization_id,
        ))).all()
        same_request = (
            existing.branch_id == request.branch_id and existing.count_number == request.count_number.upper()
            and existing.reason == request.reason and existing.reference == ((request.reference or "").strip() or None)
            and {product_id: quantity for product_id, quantity, _ in existing_rows} == requested
        )
        response = {
            "id": str(existing.id), "count_number": existing.count_number, "line_count": len(existing_rows),
            "counts": [{"product_id": str(product_id), "variance": str(variance)} for product_id, _, variance in existing_rows],
            "idempotent_replay": True,
        }
        await session.rollback()
        if not same_request:
            raise HTTPException(status_code=409, detail="Idempotency key was already used for a different stock count session")
        return response

    product_ids = list(requested)
    active_products = (await session.execute(select(Product.id).where(
        Product.id.in_(product_ids), Product.organization_id == current.organization_id, Product.status == "ACTIVE",
    ))).scalars().all()
    if len(active_products) != len(product_ids):
        raise HTTPException(status_code=422, detail="One or more products are inactive or unavailable")

    session_id = uuid4()
    count_session = InventoryCountSession(
        id=session_id, organization_id=current.organization_id, branch_id=request.branch_id,
        count_number=request.count_number.upper(), reason=request.reason,
        reference=(request.reference or "").strip() or None,
        idempotency_key=request.idempotency_key, actor_user_id=current.user_id,
    )
    session.add(count_session)
    balances: dict[UUID, BranchProductBalance] = {}
    for product_id in sorted(product_ids, key=lambda item: item.hex):
        await session.execute(insert(BranchProductBalance).values(
            organization_id=current.organization_id, branch_id=request.branch_id,
            product_id=product_id, quantity_on_hand=Decimal("0"),
        ).on_conflict_do_nothing(constraint="uq_branch_product_balances_scope"))
        balances[product_id] = (await session.execute(select(BranchProductBalance).where(
            BranchProductBalance.organization_id == current.organization_id,
            BranchProductBalance.branch_id == request.branch_id,
            BranchProductBalance.product_id == product_id,
        ).with_for_update())).scalar_one()

    for line in request.lines:
        check_revision(balances[line.product_id], line.expected_revision)
    results = []
    for product_id in sorted(product_ids, key=lambda item: item.hex):
        balance = balances[product_id]
        quantity_system = balance.quantity_on_hand
        quantity_counted = requested[product_id]
        variance = quantity_counted - quantity_system
        count_key = uuid5(request.idempotency_key, f"count-session:{product_id}")
        count = InventoryCount(
            id=uuid4(), organization_id=current.organization_id, count_session_id=session_id,
            branch_id=request.branch_id, product_id=product_id,
            quantity_system=quantity_system, quantity_counted=quantity_counted, variance=variance,
            reason=request.reason, reference=(request.reference or "").strip() or None,
            idempotency_key=count_key, actor_user_id=current.user_id,
        )
        session.add(count)
        if variance != 0:
            balance.quantity_on_hand = quantity_counted
            session.add(InventoryMovement(
                organization_id=current.organization_id, branch_id=request.branch_id,
                product_id=product_id, movement_type="COUNT_ADJUSTMENT", quantity_delta=variance,
                quantity_after=quantity_counted, reason=request.reason, reference=f"COUNT:{count.id}",
                idempotency_key=uuid5(count_key, "inventory-count-variance"), actor_user_id=current.user_id,
            ))
        results.append({"product_id": str(product_id), "quantity_system": str(quantity_system), "quantity_counted": str(quantity_counted), "variance": str(variance)})

    result = {"id": str(session_id), "count_number": count_session.count_number, "line_count": len(results), "counts": results, "idempotent_replay": False}
    try:
        await finish_command(session, current, request.branch_id, request, "STOCK_COUNT_SESSION", digest, result, session_id)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="A conflicting stock count session was recorded; refresh and retry") from exc
    return result

@router.get("/commands/{idempotency_key}")
async def inventory_command_status(idempotency_key: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await lock_command(session, current.organization_id, idempotency_key)
    command = await session.get(InventoryCommand, (current.organization_id, idempotency_key))
    if command is None:
        return {"status": "NOT_COMMITTED"}
    permission = PERMISSIONS.get(command.command_type)
    if permission is None:
        raise HTTPException(403, "Unknown inventory operation.")
    await ensure_branch_permission(session, current, permission, command.branch_id)
    if command.destination_branch_id:
        await ensure_branch_permission(session, current, permission, command.destination_branch_id)
    return {"status": "COMMITTED", "response": command.response, "command_type": command.command_type}


@router.get("/stock/reconciliation")
async def stock_reconciliation(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    await ensure_branch_permission(session, current, "INVENTORY_VIEW", branch_id)
    ledger = select(InventoryMovement.product_id, func.sum(InventoryMovement.quantity_delta).label("quantity")).where(
        InventoryMovement.organization_id == current.organization_id, InventoryMovement.branch_id == branch_id,
    ).group_by(InventoryMovement.product_id).subquery()
    # One statement provides a consistent snapshot even while a sale is committing.
    rows = (await session.execute(select(Product.id, Product.name,
        func.coalesce(BranchProductBalance.quantity_on_hand, 0), func.coalesce(ledger.c.quantity, 0))
        .outerjoin(BranchProductBalance, (BranchProductBalance.product_id == Product.id) &
            (BranchProductBalance.organization_id == Product.organization_id) & (BranchProductBalance.branch_id == branch_id))
        .outerjoin(ledger, ledger.c.product_id == Product.id)
        .where(Product.organization_id == current.organization_id)
        .order_by(Product.name, Product.id))).all()
    mismatches = [{"product_id": str(pid), "product_name": name, "on_hand": str(on_hand),
        "ledger_quantity": str(quantity), "difference": str(on_hand - quantity)}
        for pid, name, on_hand, quantity in rows if on_hand != quantity]
    return {"branch_id": str(branch_id), "products_checked": len(rows), "mismatches": mismatches,
        "status": "PASS" if not mismatches else "REVIEW_REQUIRED"}


@router.get("/lookups")
async def inventory_lookups(branch_id: UUID, current: CurrentUserContext = Depends(get_current_user_context), session: AsyncSession = Depends(get_db_session)):
    # Small operational fields only; a stock clerk does not need product-master or supplier-contact authority.
    from app.modules.authorization.services.authorization_service import AuthorizationService
    from app.modules.inventory.models import Supplier
    auth = AuthorizationService(session)
    allowed = []
    for code in ("INVENTORY_VIEW", "INVENTORY_ADJUST", "INVENTORY_TRANSFER", "PURCHASE_ORDER_CREATE", "PURCHASE_ORDER_UPDATE"):
        if await auth.has_permission(current.organization_id, current.user_id, code, branch_id=branch_id):
            await ensure_branch_permission(session, current, code, branch_id)
            allowed.append(code)
    if not allowed:
        raise HTTPException(403, "Permission denied for inventory lookups.")
    products = (await session.execute(select(Product).where(Product.organization_id == current.organization_id,
        Product.status == "ACTIVE").order_by(Product.name, Product.id))).scalars().all()
    suppliers = []
    if set(allowed) & {"PURCHASE_ORDER_CREATE", "PURCHASE_ORDER_UPDATE"}:
        suppliers = (await session.execute(select(Supplier).where(Supplier.organization_id == current.organization_id,
            Supplier.status == "ACTIVE").order_by(Supplier.name, Supplier.id))).scalars().all()
    return {"products": [_product_out(p) for p in products], "suppliers": [
        {"id": str(s.id), "supplier_code": s.supplier_code, "name": s.name, "status": s.status} for s in suppliers]}
