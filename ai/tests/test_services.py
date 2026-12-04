import logging

import pytest

from accounts.tests.factories import UserFactory
from ai import services
from ai.models import AISuggestion
from ai.providers.base import AITimeout, AIUnavailable
from tickets.models import Ticket, TicketEvent
from tickets.tests.factories import TicketFactory

pytestmark = pytest.mark.django_db

Status = AISuggestion.Status
ANSWER = {
    "category": "Réseau",
    "priority": "HIGH",
    "justification": "Plus d'accès au VPN.",
    "confidence": "HIGH",
}


@pytest.fixture
def ticket():
    return TicketFactory(title="VPN coupé", description="Plus aucun accès au VPN depuis ce matin.")


@pytest.fixture
def tech():
    return UserFactory()


# --- Asking for a suggestion ------------------------------------------------


def test_classification_is_stored_as_pending_and_ticket_untouched(categories, ticket, tech):
    suggestion = services.request_classification(ticket, requested_by=tech)

    assert suggestion.status == Status.PENDING
    assert suggestion.payload["category"] == "Réseau"  # fake provider: keyword "vpn"
    assert suggestion.provider == "fake"
    assert suggestion.latency_ms is not None
    ticket.refresh_from_db()
    assert ticket.category is None  # the AI never writes to the ticket itself


def test_same_input_is_answered_from_cache(categories, ticket, tech, stub_provider):
    provider = stub_provider(answer=ANSWER)
    first = services.request_classification(ticket, requested_by=tech)
    second = services.request_classification(ticket, requested_by=tech)

    assert first == second
    assert len(provider.calls) == 1
    assert AISuggestion.objects.count() == 1


def test_edited_ticket_gets_a_new_call(categories, ticket, tech, stub_provider):
    provider = stub_provider(answer=ANSWER)
    services.request_classification(ticket, requested_by=tech)
    ticket.description += " Le Wi-Fi aussi."
    ticket.save()
    services.request_classification(ticket, requested_by=tech)

    assert len(provider.calls) == 2


@pytest.mark.parametrize("error", [AITimeout(), AIUnavailable()], ids=["timeout", "down"])
def test_provider_failure_is_recorded_not_raised(categories, ticket, tech, stub_provider, error):
    stub_provider(error=error)
    suggestion = services.request_classification(ticket, requested_by=tech)

    assert suggestion.status == Status.FAILED
    assert suggestion.error_code == error.code
    assert suggestion.payload == {}


def test_answer_outside_schema_is_refused(categories, ticket, tech, stub_provider):
    stub_provider(answer={**ANSWER, "category": "Plomberie"})
    suggestion = services.request_classification(ticket, requested_by=tech)

    assert suggestion.status == Status.FAILED
    assert suggestion.error_code == "invalid_output"


def test_non_json_answer_is_refused(categories, ticket, tech, stub_provider):
    stub_provider(answer="Bien sûr ! Voici la catégorie : Réseau")
    assert services.request_classification(ticket, requested_by=tech).error_code == (
        "invalid_output"
    )


def test_failures_are_not_cached(categories, ticket, tech, stub_provider):
    provider = stub_provider(error=AITimeout())
    services.request_classification(ticket, requested_by=tech)
    provider.error, provider.answer = None, ANSWER
    retry = services.request_classification(ticket, requested_by=tech)

    assert retry.status == Status.PENDING
    assert len(provider.calls) == 2


def test_daily_quota_stops_calls(categories, tech, settings):
    settings.AI_DAILY_CALL_LIMIT = 1
    services.request_classification(TicketFactory(), requested_by=tech)
    with pytest.raises(services.QuotaExceeded):
        services.request_classification(TicketFactory(), requested_by=tech)


def test_no_ai_mode(categories, ticket, tech, settings):
    settings.AI_PROVIDER = "none"
    with pytest.raises(services.AIDisabled):
        services.request_classification(ticket, requested_by=tech)
    assert not AISuggestion.objects.exists()


def test_logs_contain_metadata_but_not_ticket_text(categories, ticket, tech, caplog):
    caplog.set_level(logging.INFO, logger="ai")
    services.request_classification(ticket, requested_by=tech)

    assert f"ticket={ticket.pk}" in caplog.text
    assert "VPN" not in caplog.text
    assert ticket.customer.name not in caplog.text


def test_summary(categories, ticket, tech):
    suggestion = services.request_summary(ticket, requested_by=tech)
    assert suggestion.kind == AISuggestion.Kind.SUMMARY
    assert suggestion.payload["problem"] == "VPN coupé"


# --- Human review -------------------------------------------------------------


@pytest.fixture
def pending(categories, ticket, tech, stub_provider):
    stub_provider(answer=ANSWER)
    return services.request_classification(ticket, requested_by=tech)


def test_accepting_applies_the_proposal_with_history(pending, ticket, categories, tech):
    services.review_classification(pending, reviewer=tech, accept=True)

    ticket.refresh_from_db()
    assert ticket.category == categories["Réseau"]
    assert ticket.priority == Ticket.Priority.HIGH
    pending.refresh_from_db()
    assert pending.status == Status.ACCEPTED
    assert pending.reviewed_by == tech
    types = set(ticket.events.values_list("event_type", flat=True))
    assert {
        TicketEvent.Type.CATEGORY_CHANGED,
        TicketEvent.Type.PRIORITY_CHANGED,
        TicketEvent.Type.AI_SUGGESTION_APPLIED,
    } <= types


def test_correcting_the_proposal_is_recorded_as_modified(pending, ticket, categories, tech):
    services.review_classification(
        pending,
        reviewer=tech,
        accept=True,
        category=categories["Matériel"],
        priority=Ticket.Priority.LOW,
    )

    ticket.refresh_from_db()
    assert ticket.category == categories["Matériel"]
    assert ticket.priority == Ticket.Priority.LOW
    pending.refresh_from_db()
    assert pending.status == Status.MODIFIED


def test_rejecting_leaves_the_ticket_alone(pending, ticket, tech):
    services.review_classification(pending, reviewer=tech, accept=False)

    ticket.refresh_from_db()
    assert ticket.category is None
    assert ticket.priority == Ticket.Priority.MEDIUM
    pending.refresh_from_db()
    assert pending.status == Status.REJECTED


def test_a_suggestion_is_reviewed_only_once(pending, tech):
    services.review_classification(pending, reviewer=tech, accept=False)
    with pytest.raises(services.AlreadyReviewed):
        services.review_classification(pending, reviewer=tech, accept=True)
