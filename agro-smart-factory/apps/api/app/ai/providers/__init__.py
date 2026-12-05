"""LLM provider abstraction for AGRO AI COPILOT."""

from app.ai.providers.base import ChatResult, LLMProvider, ProviderError
from app.core.config import get_settings


def get_provider() -> LLMProvider:
    """Server-side selection. A missing key falls back to the rule-based engine (never to the browser)."""
    s = get_settings()
    if s.ai_provider == "anthropic" and s.anthropic_api_key:
        from app.ai.providers.anthropic_provider import AnthropicProvider

        return AnthropicProvider()
    if s.ai_provider == "openai" and s.openai_api_key and s.openai_model:
        from app.ai.providers.openai_provider import OpenAIProvider

        return OpenAIProvider()
    from app.ai.providers.rule_based import RuleBasedProvider

    return RuleBasedProvider()


__all__ = ["ChatResult", "LLMProvider", "ProviderError", "get_provider"]
