"""OpenAI Chat Completions with function calling over the same read-only tools."""

import json
from typing import Any

import openai

from app.ai import tools as ai_tools
from app.ai.providers.base import ChatResult, ProviderError, ToolRunner, system_prompt
from app.core.config import get_settings
from app.core.context import TenantContext


class OpenAIProvider:
    name = "openai"

    def __init__(self) -> None:
        s = get_settings()
        self.model = s.openai_model or ""
        self.max_iterations = s.ai_max_tool_iterations
        self.client = openai.OpenAI(api_key=s.openai_api_key, timeout=90.0, max_retries=2)

    def chat(self, ctx: TenantContext, message: str, history: list[dict[str, str]]) -> ChatResult:
        result = ChatResult(answer="", provider=self.name, model=self.model, input_tokens=0, output_tokens=0)
        runner = ToolRunner(ctx, result)
        tools = [
            {
                "type": "function",
                "function": {"name": t.name, "description": t.description, "parameters": t.json_schema()},
            }
            for t in ai_tools.available_tools(ctx)
        ]
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt(ctx)},
            *history,
            {"role": "user", "content": message},
        ]
        try:
            for _ in range(self.max_iterations):
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,  # type: ignore[arg-type]
                    tools=tools or openai.NOT_GIVEN,
                )  # type: ignore[arg-type]
                if resp.usage:
                    result.input_tokens = (result.input_tokens or 0) + resp.usage.prompt_tokens
                    result.output_tokens = (result.output_tokens or 0) + resp.usage.completion_tokens
                msg = resp.choices[0].message
                if not msg.tool_calls:
                    result.answer = (msg.content or "").strip() or "Je n'ai pas pu formuler de réponse."
                    return result
                messages.append(msg.model_dump(exclude_none=True))
                for call in msg.tool_calls:
                    fn = getattr(call, "function", None)
                    if fn is None:
                        continue
                    try:
                        args = json.loads(fn.arguments or "{}")
                    except json.JSONDecodeError:
                        args = None
                    value, _ok = (
                        runner.run(fn.name, args)
                        if isinstance(args, dict)
                        else ({"error": "Arguments JSON invalides"}, False)
                    )
                    messages.append({"role": "tool", "tool_call_id": call.id, "content": ai_tools.json_text(value)})
        except openai.AuthenticationError as exc:
            raise ProviderError("Clé API OpenAI invalide (configuration serveur)") from exc
        except openai.RateLimitError as exc:
            raise ProviderError("Limite de débit du fournisseur IA atteinte, réessayez plus tard") from exc
        except openai.APIError as exc:
            raise ProviderError("Erreur du fournisseur IA") from exc
        result.answer = "L'analyse a nécessité trop d'étapes ; précisez votre question."
        return result
