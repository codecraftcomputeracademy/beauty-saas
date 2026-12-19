from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

import app.model_registry  # noqa: F401 -- consistent runtime/Alembic metadata
from app.core.config import settings
from app.core.health import router as health_router
from app.core.request_context import RequestContextMiddleware
from app.database import engine

from app.modules.identity.api.authentication import router as authentication_router
from app.modules.identity.api.users import router as users_router
from app.modules.authorization.api.role_assignments import (
    router as role_assignments_router,
)
from app.modules.catalog.api.services import router as services_router
from app.modules.catalog.api.service_prices import router as service_prices_router
from app.modules.organization.api.profile import router as organization_profile_router
from app.modules.organization.api.records import router as organization_records_router
from app.modules.customer.api.customers import router as customers_router
from app.modules.customer.api.lifecycle import router as customer_lifecycle_router
from app.modules.customer.api.relationships import router as customer_relationships_router
from app.modules.customer.api.leads import router as leads_router
from app.modules.scheduling.api.appointments import router as appointments_router
from app.modules.scheduling.api.appointment_operations import router as appointment_operations_router
from app.modules.scheduling.api.branch_operations import router as branch_operations_router
from app.modules.billing.api.invoices import router as billing_router
from app.modules.analytics.api.sales import router as sales_reports_router
from app.modules.analytics.api.appointments import router as appointment_reports_router
from app.modules.analytics.api.dashboard import router as dashboard_router
from app.modules.inventory.api.inventory import router as inventory_router
from app.modules.inventory.api.procurement import router as inventory_procurement_router
from app.modules.configuration.services.capability_governance import configure_capability_governance
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(
    title="Beauty SaaS API",
    version="0.1.0",
    lifespan=lifespan,
)
@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Pydantic input values may contain passwords or personal data.
    errors = [{"loc": error["loc"], "msg": error["msg"], "type": error["type"]} for error in exc.errors()]
    return JSONResponse({"detail": errors}, status_code=422)


configure_capability_governance(app)
app.add_middleware(RequestContextMiddleware)


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "X-Employee-Revision"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts, www_redirect=False)


from app.modules.employee.api.pictures import (
    router as employee_pictures_router,
)
from app.modules.employee.api.employees import router as employee_router
from app.modules.employee.api.management import router as employee_management_router
from app.modules.employee.api.configuration import router as configuration_router
from app.modules.configuration.api.governance import router as configuration_governance_router

# configure_capability_governance

app.include_router(authentication_router)
app.include_router(users_router)
app.include_router(role_assignments_router)
app.include_router(service_prices_router)
app.include_router(organization_profile_router)
app.include_router(organization_records_router)
app.include_router(customers_router)
app.include_router(customer_lifecycle_router)
from app.modules.customer.portal.api import router as customer_portal_router
from app.modules.customer.portal.staff import router as customer_portal_staff_router
app.include_router(customer_portal_router)
app.include_router(customer_portal_staff_router)
from app.modules.customer.portal.email_api import router as customer_portal_email_router
app.include_router(customer_portal_email_router)


app.include_router(customer_relationships_router)
app.include_router(leads_router)
app.include_router(appointments_router)
app.include_router(appointment_operations_router)
app.include_router(branch_operations_router)
app.include_router(billing_router)
from app.modules.billing.api.financial_controls import router as financial_controls_router
app.include_router(financial_controls_router)
app.include_router(sales_reports_router)
app.include_router(appointment_reports_router)
app.include_router(dashboard_router)
app.include_router(inventory_router)
app.include_router(inventory_procurement_router)

app.include_router(services_router)
app.include_router(employee_router)
app.include_router(employee_pictures_router)
app.include_router(employee_management_router)
app.include_router(configuration_router)
app.include_router(configuration_governance_router)

app.include_router(health_router)

from app.modules.membership.api.policies import router as membership_policy_router
app.include_router(membership_policy_router)

from app.modules.membership.api.plans import router as membership_plans_router
app.include_router(membership_plans_router)

from app.modules.membership.api.accounts import router as customer_benefit_router
app.include_router(customer_benefit_router)

from app.modules.membership.api.corrections import router as benefit_corrections_router
app.include_router(benefit_corrections_router)

from app.modules.membership.api.billing_preview import router as benefit_preview_router
app.include_router(benefit_preview_router)

from app.modules.customer.portal.appointments import router as portal_appointments_router
from app.modules.customer.portal.finances import router as portal_finances_router
app.include_router(portal_appointments_router)
app.include_router(portal_finances_router)
