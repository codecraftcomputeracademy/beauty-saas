from fastapi import FastAPI

from app.modules.identity.api.authentication import router as authentication_router
from app.modules.identity.api.users import router as users_router
from app.modules.authorization.api.role_assignments import (
    router as role_assignments_router,
)
from app.modules.catalog.api.services import router as services_router
from app.modules.catalog.api.service_prices import router as service_prices_router

app = FastAPI(
    title="Beauty SaaS API",
    version="0.1.0",
)

from fastapi.middleware.cors import CORSMiddleware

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

app.include_router(authentication_router)
app.include_router(users_router)
app.include_router(role_assignments_router)
app.include_router(service_prices_router)

app.include_router(services_router)
app.include_router(employee_router)
app.include_router(employee_pictures_router)

@app.get("/health")
def health_check():
    return {"status": "ok"}