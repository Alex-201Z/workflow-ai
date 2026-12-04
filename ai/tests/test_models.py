import pytest

from ai.models import AISuggestion
from tickets.tests.factories import TicketFactory

pytestmark = pytest.mark.django_db


def test_payload_is_stored_as_json_and_queryable_by_key():
    ticket = TicketFactory()
    AISuggestion.objects.create(
        ticket=ticket,
        kind=AISuggestion.Kind.CLASSIFICATION,
        payload={"category": "Réseau", "priority": "HIGH", "justification": "Panne générale."},
        input_hash="a" * 64,
        provider="fake",
    )
    # JSONB lets PostgreSQL filter on a key inside the document.
    found = AISuggestion.objects.get(payload__category="Réseau")
    assert found.payload["priority"] == "HIGH"
    assert found.status == AISuggestion.Status.PENDING


def test_suggestions_are_deleted_with_their_ticket():
    ticket = TicketFactory()
    AISuggestion.objects.create(
        ticket=ticket, kind=AISuggestion.Kind.SUMMARY, input_hash="b" * 64, provider="fake"
    )
    ticket.delete()
    assert not AISuggestion.objects.exists()
