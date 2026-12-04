"""Local model served by Ollama: no ticket data leaves the machine."""

import httpx

from .base import AIBadResponse, AITimeout, AIUnavailable, ProviderResponse


class OllamaProvider:
    name = "ollama"

    def __init__(self, *, base_url: str, model: str, timeout: float, transport=None):
        self.model_name = model
        self._base_url = base_url
        self._timeout = timeout
        self._transport = transport  # injected in tests (httpx.MockTransport)

    def _client(self, timeout=None) -> httpx.Client:
        return httpx.Client(
            base_url=self._base_url,
            timeout=timeout or self._timeout,
            transport=self._transport,
        )

    def complete_json(self, *, system: str, user: str, schema: dict) -> ProviderResponse:
        payload = {
            "model": self.model_name,
            "stream": False,
            # Structured output: Ollama constrains generation to this JSON schema.
            "format": schema,
            "options": {"temperature": 0},  # same input, same answer
            "keep_alive": "30m",  # keep the model in memory between calls
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            with self._client() as client:
                response = client.post("/api/chat", json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as error:
            raise AITimeout(str(error)) from error
        except httpx.HTTPError as error:  # connection refused, HTTP 4xx/5xx…
            raise AIUnavailable(str(error)) from error
        except ValueError as error:  # body is not JSON
            raise AIBadResponse("invalid JSON envelope") from error

        content = (data.get("message") or {}).get("content")
        if not content:
            raise AIBadResponse("empty answer")
        return ProviderResponse(
            content=content,
            model=self.model_name,
            input_tokens=data.get("prompt_eval_count"),
            output_tokens=data.get("eval_count"),
        )

    def warm_up(self) -> None:
        """Load the model in memory (the first load takes up to a minute)."""
        try:
            with self._client(timeout=180) as client:
                client.post(
                    "/api/generate", json={"model": self.model_name, "keep_alive": "30m"}
                ).raise_for_status()
        except httpx.HTTPError as error:
            raise AIUnavailable(str(error)) from error
