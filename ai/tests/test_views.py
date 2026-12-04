import pytest
from django.urls import reverse

from accounts.tests.factories import ClientUserFactory, UserFactory
from ai import services
from ai.models import AISuggestion
from ai.providers.base import AIUnavailable
from tickets.tests.factories import TicketFactory

pytestmark = pytest.mark.django_db
HTMX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def ticket(categories):
    return TicketFactory(title="Virus", description="Un lien suspect a été ouvert.")


@pytest.fixture
def tech_client(client):
    client.force_login(UserFactory())
    return client


def test_staff_page_loads_ai_panel_lazily(tech_client, ticket):
    content = tech_client.get(reverse("tickets:detail", args=[ticket.pk])).content.decode()
    assert reverse("ai:panel", args=[ticket.pk]) in content


def test_client_sees_no_ai_and_cannot_call_it(client, ticket):
    client.force_login(ClientUserFactory(customer=ticket.customer))

    page = client.get(reverse("tickets:detail", args=[ticket.pk])).content.decode()
    assert "ai-panel" not in page
    assert client.get(reverse("ai:panel", args=[ticket.pk])).status_code == 403
    assert client.post(reverse("ai:classify", args=[ticket.pk])).status_code == 403


def test_unclassified_ticket_triggers_one_automatic_proposal(tech_client, ticket):
    response = tech_client.get(reverse("ai:panel", args=[ticket.pk]), **HTMX)
    assert response.context["auto_classify"] is True

    services.request_classification(ticket, requested_by=None)
    response = tech_client.get(reverse("ai:panel", args=[ticket.pk]), **HTMX)
    assert response.context["auto_classify"] is False  # never twice


def test_classify_returns_the_panel_with_a_review_form(tech_client, ticket):
    response = tech_client.post(reverse("ai:classify", args=[ticket.pk]), **HTMX)

    content = response.content.decode()
    assert response.status_code == 200
    assert "Sécurité" in content
    assert "Appliquer au ticket" in content


def test_provider_down_keeps_the_page_working(tech_client, ticket, stub_provider):
    stub_provider(error=AIUnavailable())
    response = tech_client.post(reverse("ai:classify", args=[ticket.pk]), **HTMX)

    assert response.status_code == 200
    assert "pas pu répondre" in response.content.decode()  # the apostrophe is HTML-escaped
    assert tech_client.get(reverse("tickets:detail", args=[ticket.pk])).status_code == 200


def test_review_applies_and_asks_htmx_to_reload(tech_client, ticket, categories):
    suggestion = services.request_classification(ticket, requested_by=None)
    prefix = f"s{suggestion.pk}"

    response = tech_client.post(
        reverse("ai:review", args=[suggestion.pk]),
        {
            "decision": "accept",
            f"{prefix}-category": categories["Sécurité"].pk,
            f"{prefix}-priority": 4,
        },
        **HTMX,
    )

    assert response.status_code == 204
    assert response["HX-Refresh"] == "true"
    ticket.refresh_from_db()
    assert ticket.category == categories["Sécurité"]
    suggestion.refresh_from_db()
    assert suggestion.status == AISuggestion.Status.ACCEPTED


def test_client_cannot_review(client, ticket):
    suggestion = services.request_classification(ticket, requested_by=None)
    client.force_login(ClientUserFactory(customer=ticket.customer))

    response = client.post(reverse("ai:review", args=[suggestion.pk]), {"decision": "accept"})

    assert response.status_code == 403
    ticket.refresh_from_db()
    assert ticket.category is None


def test_no_ai_mode_panel(tech_client, ticket, settings):
    settings.AI_PROVIDER = "none"
    response = tech_client.get(reverse("ai:panel", args=[ticket.pk]), **HTMX)
    assert "Mode sans IA" in response.content.decode()
