from fastapi import APIRouter

from app.api.v1 import auth, company, platform

api_router = APIRouter(prefix="/api/v1")
for module in (auth, platform, company):
    api_router.include_router(module.router)
