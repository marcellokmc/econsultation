"""Conversation persistence + audit around the selected provider."""

import logging
import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select

from app.ai import tools as ai_tools
from app.ai.providers import ChatResult, ProviderError, get_provider
from app.core.context import TenantContext
from app.core.errors import NotFound
from app.models.operations import AIAuditLog, AIConversation, AIMessage

logger = logging.getLogger("asf.ai")
HISTORY_MESSAGES = 10

SUGGESTIONS: list[tuple[str, str]] = [
    ("dashboard.read", "Fais-moi la synthèse de la semaine"),
    ("stock.read", "Quels lots arrivent à péremption dans les 15 jours ?"),
    ("stock.read", "Quels articles dois-je réapprovisionner ?"),
    ("stock.read", "Combien de jours de stock me reste-t-il ?"),
    ("production.read", "Quels OF sont en cours ?"),
    ("quality.read", "Quelles non-conformités sont ouvertes ?"),
    ("finance.read", "Quel est le coût de revient et la marge du mois ?"),
    ("sales.read", "Quelles sont les ventes des 30 derniers jours ?"),
    ("maintenance.read", "Quelles machines tombent le plus en panne ?"),
    ("energy.read", "Quelle est notre consommation d'énergie ce mois-ci ?"),
    ("dashboard.read", "Y a-t-il des anomalies sur les 90 derniers jours ?"),
]


def suggestions(ctx: TenantContext) -> list[str]:
    return [q for perm, q in SUGGESTIONS if ctx.has(perm)]


def _own_conversation(ctx: TenantContext, conversation_id: uuid.UUID) -> AIConversation:
    conv = ctx.db.get(AIConversation, conversation_id)
    # conversations are private to their author, inside the tenant
    if conv is None or conv.tenant_id != ctx.tenant_id or conv.user_id != ctx.user_id:
        raise NotFound("Conversation introuvable")
    return conv


def get_conversation(ctx: TenantContext, conversation_id: uuid.UUID) -> AIConversation:
    return _own_conversation(ctx, conversation_id)


def list_conversations(ctx: TenantContext) -> list[AIConversation]:
    return list(
        ctx.db.scalars(
            select(AIConversation)
            .where(AIConversation.tenant_id == ctx.tenant_id, AIConversation.user_id == ctx.user_id)
            .order_by(AIConversation.updated_at.desc())
            .limit(100)
        )
    )


def chat(ctx: TenantContext, message: str, conversation_id: uuid.UUID | None) -> dict[str, Any]:
    if conversation_id:
        conv = _own_conversation(ctx, conversation_id)
    else:
        conv = AIConversation(tenant_id=ctx.tenant_id, user_id=ctx.user_id, title=message.strip()[:120])
        ctx.db.add(conv)
        ctx.db.flush()
    history = [{"role": m.role, "content": m.content} for m in conv.messages[-HISTORY_MESSAGES:]]
    provider = get_provider()
    start = time.perf_counter()
    status, error = "ok", None
    try:
        result = provider.chat(ctx, message, history)
    except ProviderError as exc:
        # Graceful degradation: answer with the local engine, keep the error in the audit log.
        logger.warning("ai_provider_error", extra={"provider": provider.name, "error": str(exc)})
        status, error = "error", str(exc)
        from app.ai.providers.rule_based import RuleBasedProvider

        result = RuleBasedProvider().chat(ctx, message, history)
        result.answer = f"(Assistant externe indisponible : {exc}. Réponse du moteur local.)\n\n{result.answer}"
    latency = int((time.perf_counter() - start) * 1000)
    payload = _payload(result)
    ctx.db.add(AIMessage(tenant_id=ctx.tenant_id, conversation_id=conv.id, role="user", content=message))
    ctx.db.add(
        AIMessage(
            tenant_id=ctx.tenant_id, conversation_id=conv.id, role="assistant", content=result.answer, data=payload
        )
    )
    ctx.db.add(
        AIAuditLog(
            tenant_id=ctx.tenant_id,
            conversation_id=conv.id,
            user_id=ctx.user_id,
            provider=result.provider,
            model=result.model,
            question=message[:4000],
            tools_called=[{k: v for k, v in asdict(c).items()} for c in result.tool_calls],
            tools_denied=result.tools_denied,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            latency_ms=latency,
            status=status,
            error=error,
        )
    )
    conv.updated_at = datetime.now(UTC)
    ctx.db.flush()
    return {"conversation_id": conv.id, "answer": result.answer, **payload, "provider": result.provider}


def _payload(result: ChatResult) -> dict[str, Any]:
    return ai_tools.to_jsonable({"sources": result.sources, "missing_data": result.missing_data, "data": result.data})
