from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .base import AIProvider, AIProviderError, ProviderResponse
from .fake import FakeProvider
from .ollama import OllamaProvider

__all__ = ["AIProvider", "AIProviderError", "ProviderResponse", "ai_enabled", "get_provider"]


def ai_enabled() -> bool:
    return settings.AI_PROVIDER != "none"


def get_provider() -> AIProvider:
    """Factory: the only place that knows which provider is configured."""
    name = settings.AI_PROVIDER
    if name == "fake":
        return FakeProvider()
    if name == "ollama":
        return OllamaProvider(
            base_url=settings.OLLAMA_BASE_URL,
            model=settings.OLLAMA_MODEL,
            timeout=settings.AI_TIMEOUT_SECONDS,
        )
    raise ImproperlyConfigured(f"Unknown AI_PROVIDER: {name!r}")
