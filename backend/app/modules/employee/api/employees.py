
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.core.dependencies import (
    get_current_user_context,
    get_db_session,
    require_permission,
)
from app.modules.employee.schemas.employee import (
    EmployeeCreate,
    EmployeeResponse,
    EmployeeUpdate,
)
from app.modules.employee.services.employee_service import (
    create_employee as create_employee_record,
    delete_employee as delete_employee_record,
    get_employee as get_employee_record,
    list_employees as list_employee_records,
    update_employee as update_employee_record,
)


router = APIRouter(
    prefix="/employees",
    tags=["Employees"],
)


@router.post(
    "",
    response_model=EmployeeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission("EMPLOYEE_CREATE"))],
)
async def create_employee(
    request: EmployeeCreate,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    try:
        employee = await create_employee_record(
            db=session,
            organization_id=current_user.organization_id,
            data=request,
        )
        await session.commit()
        await session.refresh(employee)
        return employee

    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Employee code already exists or a related database constraint was violated.",
        ) from exc


@router.get(
    "",
    response_model=list[EmployeeResponse],
    dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))],
)
async def list_employees(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    return await list_employee_records(
        db=session,
        organization_id=current_user.organization_id,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/{employee_id}",
    response_model=EmployeeResponse,
    dependencies=[Depends(require_permission("EMPLOYEE_VIEW"))],
)
async def get_employee(
    employee_id: UUID,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    employee = await get_employee_record(
        db=session,
        organization_id=current_user.organization_id,
        employee_id=employee_id,
    )

    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )

    return employee


@router.patch(
    "/{employee_id}",
    response_model=EmployeeResponse,
    dependencies=[Depends(require_permission("EMPLOYEE_UPDATE"))],
)
async def update_employee(
    employee_id: UUID,
    request: EmployeeUpdate,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    try:
        employee = await update_employee_record(
            db=session,
            organization_id=current_user.organization_id,
            employee_id=employee_id,
            data=request,
        )

        if employee is None:
            await session.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Employee not found",
            )

        await session.commit()
        await session.refresh(employee)
        return employee

    except ValueError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The update conflicts with an existing employee record or database constraint.",
        ) from exc


@router.delete(
    "/{employee_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permission("EMPLOYEE_DELETE"))],
)
async def delete_employee(
    employee_id: UUID,
    current_user: CurrentUserContext = Depends(
        get_current_user_context
    ),
    session: AsyncSession = Depends(get_db_session),
):
    try:
        deleted = await delete_employee_record(
            db=session,
            organization_id=current_user.organization_id,
            employee_id=employee_id,
        )

        if not deleted:
            await session.rollback()
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Employee not found",
            )

        await session.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This employee cannot be deleted because related records exist.",
        ) from exc
