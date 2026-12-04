import pytest

from accounts.tests.factories import ClientUserFactory, UserFactory
from customers.tests.factories import CustomerFactory
from tickets import services
from tickets.models import Ticket, TicketEvent
from tickets.tests.factories import CategoryFactory, TagFactory, TicketFactory

pytestmark = pytest.mark.django_db


def test_create_ticket_ignores_customer_given_for_a_client():
    client_user = ClientUserFactory()
    ticket = services.create_ticket(
        author=client_user, title="t", description="d", customer=CustomerFactory()
    )
    assert ticket.customer == client_user.customer


def test_create_ticket_sets_tags_and_logs_creation():
    tag = TagFactory(name="vpn")
    ticket = services.create_ticket(
        author=UserFactory(), title="t", description="d", customer=CustomerFactory(), tags=[tag]
    )
    assert list(ticket.tags.all()) == [tag]
    assert ticket.events.get().event_type == TicketEvent.Type.CREATED


def test_update_without_change_writes_no_history():
    ticket = TicketFactory()
    events = services.update_ticket(
        ticket,
        actor=UserFactory(),
        data={"priority": ticket.priority, "category": None, "assigned_to": None},
    )
    assert events == []
    assert not TicketEvent.objects.exists()


def test_update_stores_codes_and_names_in_history():
    category = CategoryFactory(name="Réseau")
    ticket = TicketFactory(priority=Ticket.Priority.LOW)
    services.update_ticket(
        ticket,
        actor=UserFactory(),
        data={"priority": Ticket.Priority.CRITICAL, "category": category},
    )
    priority_event = ticket.events.get(event_type=TicketEvent.Type.PRIORITY_CHANGED)
    category_event = ticket.events.get(event_type=TicketEvent.Type.CATEGORY_CHANGED)
    assert (priority_event.old_value, priority_event.new_value) == ("1", "4")
    assert (category_event.old_value, category_event.new_value) == ("", "Réseau")
