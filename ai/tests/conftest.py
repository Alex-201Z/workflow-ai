import json

import pytest

from ai.providers.base import ProviderResponse
from tickets.tests.factories import CategoryFactory


@pytest.fixture(autouse=True)
def _fake_ai(settings):
    """Tests never reach a real model, whatever the local .env says."""
    settings.AI_PROVIDER = "fake"
    settings.AI_DAILY_CALL_LIMIT = 200


@pytest.fixture
def categories(db):
    return {
        name: CategoryFactory(name=name, description=f"Problèmes de {name.lower()}")
        for name in ["Matériel", "Réseau", "Sécurité"]
    }


class StubProvider:
    """A provider whose answer (or failure) each test chooses."""

    name = "stub"
    model_name = "stub-model"

    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer, error, []

    def complete_json(self, *, system, user, schema):
        self.calls.append({"system": system, "user": user, "schema": schema})
        if self.error:
            raise self.error
        content = self.answer if isinstance(self.answer, str) else json.dumps(self.answer)
        return ProviderResponse(content=content, model=self.model_name, input_tokens=120)


@pytest.fixture
def stub_provider(monkeypatch):
    """Usage: provider = stub_provider(answer={...}) or stub_provider(error=AITimeout())."""

    def install(**kwargs):
        provider = StubProvider(**kwargs)
        monkeypatch.setattr("ai.services.get_provider", lambda: provider)
        return provider

    return install
