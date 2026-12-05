from fastapi import APIRouter

from app.api.v1 import (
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
)

api_router = APIRouter(prefix="/api/v1")
for module in (auth, platform, company, catalog, stock, production, quality, sales, operations, documents, insights):
    api_router.include_router(module.router)
