"""The contract every AI provider fulfils.

The rest of the application only knows this interface: "here is a system
prompt, a user message and a JSON schema; give me JSON back". Changing
provider (local Ollama, a cloud API, a fake for tests) means writing one
class, without touching views, services or templates.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ProviderResponse:
    content: str  # raw JSON text, validated later by the service
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class AIProviderError(Exception):
    """Base class: the provider could not give a usable answer."""

    code = "provider_error"


class AIUnavailable(AIProviderError):
    code = "unavailable"


class AITimeout(AIProviderError):
    code = "timeout"


class AIBadResponse(AIProviderError):
    code = "bad_response"


class AIProvider(Protocol):
    name: str
    model_name: str

    def complete_json(self, *, system: str, user: str, schema: dict) -> ProviderResponse: ...
