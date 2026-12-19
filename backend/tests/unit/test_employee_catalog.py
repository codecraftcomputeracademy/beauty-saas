from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth_context import CurrentUserContext
from app.model_registry import Designation, Skill
from app.modules.employee.api import configuration as api


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "model, list_items, create_item, set_status",
    [
        (Designation, api.list_designations, api.create_designation, api.set_designation_status),
        (Skill, api.list_skills, api.create_skill, api.set_skill_status),
    ],
)
async def test_employee_catalog_responses(model, list_items, create_item, set_status):
    current = CurrentUserContext(user_id=uuid4(), organization_id=uuid4())
    session = AsyncMock(spec=AsyncSession)
    result = Mock()
    session.execute.return_value = result
    item_id = uuid4()

    def populate_defaults(item):
        item.id = item_id
        item.status = "ACTIVE"

    session.refresh.side_effect = populate_defaults
    request = api.CatalogItemIn(code=" stylist ", name=" Stylist ")
    expected = {
        "id": str(item_id), "code": "STYLIST", "name": "Stylist",
        "description": None, "status": "ACTIVE",
    }
    assert await create_item(request, current, session) == expected
    item = session.add.call_args.args[0]
    assert isinstance(item, model)
    assert item.organization_id == current.organization_id

    result.scalars.return_value.all.return_value = [item]
    assert await list_items(current, session) == [expected]

    result.scalar_one_or_none.return_value = item
    inactive = api.StatusIn(status="INACTIVE")
    assert await set_status(item_id, inactive, current, session) == {**expected, "status": "INACTIVE"}
