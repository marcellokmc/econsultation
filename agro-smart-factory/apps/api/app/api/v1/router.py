from fastapi import APIRouter

from app.api.v1 import (
    ai,
    auth,
    catalog,
    company,
    documents,
    insights,
    operations,
    platform,
    production,
    quality,
    sales,
    stock,
    sync,
)

api_router = APIRouter(prefix="/api/v1")
MODULES = (
    auth,
    platform,
    company,
    catalog,
    stock,
    production,
    quality,
    sales,
    operations,
    documents,
    insights,
    ai,
    sync,
)
for module in MODULES:
    api_router.include_router(module.router)
