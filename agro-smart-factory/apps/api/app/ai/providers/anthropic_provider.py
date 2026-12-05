"""Claude (Anthropic Messages API) with a manual tool-use loop over our read-only tools.

The API key is read from server settings only; it is never sent to the browser.
"""

from typing import Any

import anthropic

from app.ai import tools as ai_tools
from app.ai.providers.base import ChatResult, ProviderError, ToolRunner, system_prompt
from app.core.config import get_settings
from app.core.context import TenantContext


class AnthropicProvider:
    name = "anthropic"

    def __init__(self) -> None:
        s = get_settings()
        self.model = s.anthropic_model
        self.effort = s.ai_effort
        self.max_iterations = s.ai_max_tool_iterations
        self.refusal_fallback = s.ai_refusal_fallback
        self.client = anthropic.Anthropic(api_key=s.anthropic_api_key, timeout=90.0, max_retries=2)

    def _request(self, ctx: TenantContext, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": 16000,
            "system": system_prompt(ctx),
            "tools": tools,
            "messages": messages,
            "output_config": {"effort": self.effort},
        }
        if self.refusal_fallback:
            # Server-side fallback on a safety decline (routes by refusal category).
            return self.client.beta.messages.create(
                **kwargs, betas=["server-side-fallback-2026-07-01"], fallbacks="default"
            )
        return self.client.messages.create(**kwargs)

    def chat(self, ctx: TenantContext, message: str, history: list[dict[str, str]]) -> ChatResult:
        result = ChatResult(answer="", provider=self.name, model=self.model, input_tokens=0, output_tokens=0)
        runner = ToolRunner(ctx, result)
        tools = [
            {"name": t.name, "description": t.description, "input_schema": t.json_schema()}
            for t in ai_tools.available_tools(ctx)
        ]
        messages: list[dict[str, Any]] = [{"role": m["role"], "content": m["content"]} for m in history]
        messages.append({"role": "user", "content": message})
        response = None
        try:
            for _ in range(self.max_iterations):
                response = self._request(ctx, messages, tools)
                result.input_tokens = (result.input_tokens or 0) + response.usage.input_tokens
                result.output_tokens = (result.output_tokens or 0) + response.usage.output_tokens
                result.model = response.model
                if response.stop_reason == "refusal":
                    result.answer = (
                        "Je ne peux pas répondre à cette demande. Reformulez votre question sur les "
                        "données de production, de stock, de qualité ou de ventes."
                    )
                    return result
                if response.stop_reason == "pause_turn":
                    messages.append({"role": "assistant", "content": response.content})
                    continue
                tool_uses = [b for b in response.content if b.type == "tool_use"]
                if response.stop_reason != "tool_use" or not tool_uses:
                    break
                messages.append({"role": "assistant", "content": response.content})
                results = []
                for block in tool_uses:
                    value, ok = runner.run(block.name, dict(block.input) if block.input else {})
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": ai_tools.json_text(value),
                            "is_error": not ok,
                        }
                    )
                messages.append({"role": "user", "content": results})  # all results in one message
        except anthropic.AuthenticationError as exc:
            raise ProviderError("Clé API Anthropic invalide (configuration serveur)") from exc
        except anthropic.RateLimitError as exc:
            raise ProviderError("Limite de débit du fournisseur IA atteinte, réessayez plus tard") from exc
        except anthropic.APIStatusError as exc:
            raise ProviderError(f"Erreur du fournisseur IA ({exc.status_code})") from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError("Fournisseur IA injoignable") from exc
        if response is None:
            raise ProviderError("Aucune réponse du fournisseur IA")
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if response.stop_reason == "tool_use":
            text = text or "L'analyse a nécessité trop d'étapes ; précisez votre question."
        if response.stop_reason == "max_tokens":
            text += "\n\n(Réponse tronquée.)"
        result.answer = text or "Je n'ai pas pu formuler de réponse."
        return result
