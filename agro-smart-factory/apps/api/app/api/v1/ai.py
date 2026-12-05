"""AGRO AI COPILOT: chat, conversations, suggestions, forecasts, anomalies (read-only)."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import Field

from app.ai import forecast, service
from app.ai import tools as ai_tools
from app.core.context import TenantContext, require
from app.core.errors import NotFound, ValidationFailed
from app.models.catalog import Item
from app.schemas.common import In, Out
from app.services.common import get_owned

router = APIRouter(prefix="/ai", tags=["ai"])
AI = Annotated[TenantContext, Depends(require("ai.use"))]


class ChatIn(In):
    message: str = Field(min_length=2, max_length=2000)
    conversation_id: uuid.UUID | None = None


class MessageOut(Out):
    role: str
    content: str
    data: dict[str, Any]
    created_at: datetime


class ConversationOut(Out):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


@router.post("/chat")
def chat(data: ChatIn, ctx: AI) -> dict[str, Any]:
    return service.chat(ctx, data.message, data.conversation_id)


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(ctx: AI) -> Any:
    return service.list_conversations(ctx)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def conversation(conversation_id: uuid.UUID, ctx: AI) -> Any:
    return service.get_conversation(ctx, conversation_id)


@router.get("/suggestions")
def suggestions(ctx: AI) -> dict[str, Any]:
    return {
        "suggestions": service.suggestions(ctx),
        "tools": [{"name": t.name, "label": t.label} for t in ai_tools.available_tools(ctx)],
    }


@router.get("/forecast/{kind}")
def forecast_endpoint(
    kind: Literal["sales", "material_needs", "stock"],
    ctx: AI,
    item_id: uuid.UUID | None = None,
    horizon_days: int = Query(30, ge=7, le=180),
) -> dict[str, Any]:
    if kind == "sales":
        ctx.require("sales.read")
        if item_id is None:
            raise ValidationFailed("item_id est requis pour une prévision des ventes")
        get_owned(ctx, Item, item_id, "Article")
        return ai_tools.to_jsonable(forecast.sales_forecast(ctx, item_id, horizon_days))
    ctx.require("stock.read")
    if kind == "material_needs":
        ctx.require("recipes.read")  # need ÷ forecast would reveal recipe ratios
        return ai_tools.to_jsonable(forecast.material_needs(ctx, horizon_days))
    if item_id:
        get_owned(ctx, Item, item_id, "Article")
    return ai_tools.to_jsonable(forecast.stock_cover(ctx, item_id))


@router.get("/anomalies")
def anomalies(ctx: AI, days: int = Query(90, ge=14, le=366)) -> dict[str, Any]:
    if not ctx.has("dashboard.read"):
        raise NotFound("Indisponible")
    return ai_tools.to_jsonable(forecast.anomalies(ctx, days))
