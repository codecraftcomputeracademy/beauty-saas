from fastapi import FastAPI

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
from app.modules.customer.api.relationships import router as customer_relationships_router
from app.modules.customer.api.leads import router as leads_router
from app.modules.scheduling.api.appointments import router as appointments_router
from app.modules.scheduling.api.appointment_operations import router as appointment_operations_router
from app.modules.scheduling.api.branch_operations import router as branch_operations_router
from app.modules.billing.api.invoices import router as billing_router
from app.modules.analytics.api.sales import router as sales_reports_router
from app.modules.analytics.api.appointments import router as appointment_reports_router
from app.modules.inventory.api.inventory import router as inventory_router
from app.modules.inventory.api.procurement import router as inventory_procurement_router
from app.modules.configuration.services.capability_governance import configure_capability_governance
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Beauty SaaS API",
    version="0.1.0",
)
configure_capability_governance(app)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://test-beauty.localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
app.include_router(customer_relationships_router)
app.include_router(leads_router)
app.include_router(appointments_router)
app.include_router(appointment_operations_router)
app.include_router(branch_operations_router)
app.include_router(billing_router)
app.include_router(sales_reports_router)
app.include_router(appointment_reports_router)
app.include_router(inventory_router)
app.include_router(inventory_procurement_router)

app.include_router(services_router)
app.include_router(employee_router)
app.include_router(employee_pictures_router)
app.include_router(employee_management_router)
app.include_router(configuration_router)
app.include_router(configuration_governance_router)

@app.get("/health")
def health_check():
    return {"status": "ok"}
