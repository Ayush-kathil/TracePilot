"""LLM provider abstraction supporting Ollama, external APIs, and graceful fallback."""

import json
from typing import Protocol

import httpx

from app.core.config import get_settings
from app.investigation.providers.prompts import SYSTEM_PROMPT
from app.investigation.providers.schemas import StructuredAnalysisOutput


class ProviderUnavailableError(RuntimeError):
    """Raised when an external or local LLM provider fails or is unreachable."""


class LLMProvider(Protocol):
    """Unified interface for structured investigation synthesis."""

    provider_name: str
    model_name: str

    async def analyze(self, prompt: str, timeout_seconds: float = 20.0) -> StructuredAnalysisOutput:
        ...


class OllamaProvider:
    """Local Ollama provider using /api/chat with JSON format."""

    provider_name = "ollama"

    def __init__(self, base_url: str, model_name: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name

    async def analyze(
        self, prompt: str, timeout_seconds: float = 20.0
    ) -> StructuredAnalysisOutput:
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": self.model_name,
                        "stream": False,
                        "format": "json",
                        "messages": [
                            {"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                content = resp.json()["message"]["content"]
                return StructuredAnalysisOutput.model_validate_json(content)
        except Exception as exc:
            raise ProviderUnavailableError(f"Ollama provider failed: {exc}") from exc


class OpenAICompatibleProvider:
    """Optional OpenAI-compatible external provider configured via environment variables."""

    provider_name = "openai"

    def __init__(self, api_key: str, model_name: str = "gpt-4o-mini") -> None:
        self.api_key = api_key
        self.model_name = model_name

    async def analyze(
        self, prompt: str, timeout_seconds: float = 20.0
    ) -> StructuredAnalysisOutput:
        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model_name,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": prompt},
                        ],
                    },
                )
                resp.raise_for_status()
                raw = resp.json()["choices"][0]["message"]["content"]
                return StructuredAnalysisOutput.model_validate(json.loads(raw))
        except Exception as exc:
            raise ProviderUnavailableError(f"OpenAI provider failed: {exc}") from exc


def get_configured_llm_provider() -> LLMProvider | None:
    """Return configured LLM provider, or None for deterministic mode."""
    settings = get_settings()
    if settings.llm_provider == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model_name=settings.ollama_model,
        )
    if settings.llm_provider == "openai" and settings.openai_api_key:
        return OpenAICompatibleProvider(
            api_key=settings.openai_api_key,
            model_name=settings.external_llm_model or "gpt-4o-mini",
        )
    return None
