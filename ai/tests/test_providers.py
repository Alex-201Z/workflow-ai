"""The Ollama client is tested without Ollama: httpx.MockTransport plays the
server, so every network outcome (answer, timeout, refusal, garbage) can be
produced on demand, in CI, in milliseconds."""

import json

import httpx
import pytest
from django.core.exceptions import ImproperlyConfigured

from ai.providers import FakeProvider, get_provider
from ai.providers.base import AIBadResponse, AITimeout, AIUnavailable
from ai.providers.ollama import OllamaProvider

SCHEMA = {"type": "object", "properties": {"category": {"enum": ["Réseau"]}}}


def make_provider(handler):
    return OllamaProvider(
        base_url="http://ollama.test",
        model="test-model",
        timeout=5,
        transport=httpx.MockTransport(handler),
    )


def call(provider):
    return provider.complete_json(system="sys", user="usr", schema=SCHEMA)


def test_sends_schema_and_deterministic_options_and_reads_answer():
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "message": {"content": '{"category": "Réseau"}'},
                "prompt_eval_count": 210,
                "eval_count": 42,
            },
        )

    response = call(make_provider(handler))

    assert seen["format"] == SCHEMA  # structured output
    assert seen["options"]["temperature"] == 0
    assert seen["stream"] is False
    assert [m["role"] for m in seen["messages"]] == ["system", "user"]
    assert response.content == '{"category": "Réseau"}'
    assert (response.input_tokens, response.output_tokens) == (210, 42)


@pytest.mark.parametrize(
    ("handler", "expected"),
    [
        (lambda r: (_ for _ in ()).throw(httpx.ReadTimeout("slow")), AITimeout),
        (lambda r: (_ for _ in ()).throw(httpx.ConnectError("refused")), AIUnavailable),
        (lambda r: httpx.Response(500, text="model crashed"), AIUnavailable),
        (lambda r: httpx.Response(200, text="<html>proxy</html>"), AIBadResponse),
        (lambda r: httpx.Response(200, json={"message": {"content": ""}}), AIBadResponse),
    ],
    ids=["timeout", "server-down", "http-500", "not-json", "empty-answer"],
)
def test_network_failures_become_typed_errors(handler, expected):
    with pytest.raises(expected):
        call(make_provider(handler))


def test_fake_provider_only_answers_allowed_categories():
    schema = {"properties": {"category": {"enum": ["Matériel", "Sécurité"]}}}
    response = FakeProvider().complete_json(
        system="", user="Titre : Virus\nDescription : lien suspect", schema=schema
    )
    result = json.loads(response.content)
    assert result["category"] == "Sécurité"
    assert result["priority"] == "CRITICAL"


def test_factory_follows_settings(settings):
    settings.AI_PROVIDER = "ollama"
    assert isinstance(get_provider(), OllamaProvider)
    settings.AI_PROVIDER = "fake"
    assert isinstance(get_provider(), FakeProvider)
    settings.AI_PROVIDER = "typo"
    with pytest.raises(ImproperlyConfigured):
        get_provider()
