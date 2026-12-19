from fastapi import HTTPException
from sqlalchemy import and_, select
from app.modules.organization.models.branch import Branch
from app.modules.catalog.models.service import Service
from app.modules.catalog.models.service_category import ServiceCategory
from app.modules.catalog.models.branch_service import BranchService

async def normalized_definition(session,current,definition):
    branches=(await session.scalars(select(Branch).where(
        Branch.organization_id==current.organization_id, Branch.id.in_(definition.eligible_branch_ids),
        Branch.status=="ACTIVE",Branch.currency_code==definition.currency_code
    ).with_for_update(read=True))).all()
    if len(branches)!=len(definition.eligible_branch_ids):
        raise HTTPException(422,"Every eligible branch must be active, belong to this organization and use the plan currency")
    service_ids=[item.service_id for item in definition.components]
    services=(await session.scalars(select(Service).join(ServiceCategory,
        and_(ServiceCategory.id==Service.category_id,ServiceCategory.organization_id==Service.organization_id)).where(
        Service.organization_id==current.organization_id,Service.id.in_(service_ids),
        Service.status=="ACTIVE",ServiceCategory.status=="ACTIVE").with_for_update(read=True,of=Service))).all() if service_ids else []
    if len(services)!=len(service_ids):
        raise HTTPException(422,"Choose active services from this organization")
    if any(service.branch_id is not None and any(branch.id != service.branch_id for branch in branches) for service in services):
        raise HTTPException(422,"A branch-specific service can only be packaged at its own branch")
    if services:
        available=set((await session.execute(select(BranchService.branch_id,BranchService.service_id).where(
            BranchService.organization_id==current.organization_id,BranchService.branch_id.in_(definition.eligible_branch_ids),
            BranchService.service_id.in_(service_ids),BranchService.status.is_(True)))).all())
        if any((branch.id,service.id) not in available for branch in branches for service in services):
            raise HTTPException(422,"Every selected branch must offer all services included in the package")
    result=definition.model_dump(mode="json")
    result["schema_version"]=1
    result["service_scope"]="ALL" if definition.kind=="MEMBERSHIP" else "PACKAGE_COMPONENTS"
    result["eligible_branches"]=[{"id":str(branch.id),"name":branch.name} for branch in sorted(branches,key=lambda item:str(item.id))]
    by_id={str(service.id):service for service in services}
    for item in result["components"]:
        item["service_name"]=by_id[item["service_id"]].name
        item["service_code"]=by_id[item["service_id"]].code
    return result
