"""Offline synchronisation endpoints."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from app.core.context import TenantContext, get_context
from app.services import sync as svc

router = APIRouter(prefix="/sync", tags=["sync"])
Ctx = Annotated[TenantContext, Depends(get_context)]


@router.get("/snapshot")
def snapshot(ctx: Ctx) -> dict[str, Any]:
    return svc.snapshot(ctx)


@router.post("/operations")
def operations(data: svc.BatchIn, ctx: Ctx) -> dict[str, Any]:
    """Each operation is checked against the user's permissions; see `allowed_op_types` in the snapshot."""
    return svc.process_batch(ctx, data)
