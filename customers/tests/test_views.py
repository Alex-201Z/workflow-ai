import pytest
from django.urls import reverse

from accounts.models import User
from accounts.tests.factories import UserFactory
from customers.models import Customer
from customers.tests.factories import CustomerFactory
from tickets.models import Ticket
from tickets.tests.factories import TicketFactory

pytestmark = pytest.mark.django_db


def test_list_shows_ticket_counts_computed_by_the_database(client):
    customer = CustomerFactory(name="Boulangerie")
    TicketFactory.create_batch(2, customer=customer)
    TicketFactory(customer=customer, status=Ticket.Status.CLOSED, resolved_at="2026-01-01T10:00Z")
    client.force_login(UserFactory())

    rows = client.get(reverse("customers:list")).context["object_list"]
    row = next(c for c in rows if c.pk == customer.pk)

    assert (row.ticket_count, row.open_ticket_count) == (3, 2)


def test_search_by_name(client):
    CustomerFactory(name="Boulangerie Lemaire")
    CustomerFactory(name="Transports Garnier")
    client.force_login(UserFactory())
    response = client.get(reverse("customers:list"), {"q": "boulang"})
    assert [c.name for c in response.context["object_list"]] == ["Boulangerie Lemaire"]


def test_manager_creates_a_customer_with_normalised_email(client):
    client.force_login(UserFactory(role=User.Role.MANAGER))
    response = client.post(
        reverse("customers:create"),
        {"name": "Garage Martin", "contact_email": "  Contact@Garage-Martin.example "},
    )
    customer = Customer.objects.get()
    assert response.status_code == 302
    assert customer.contact_email == "contact@garage-martin.example"


def test_duplicate_email_is_reported_as_a_form_error(client):
    CustomerFactory(contact_email="contact@x.example")
    client.force_login(UserFactory(role=User.Role.MANAGER))
    response = client.post(
        reverse("customers:create"), {"name": "Doublon", "contact_email": "CONTACT@x.example"}
    )
    assert response.status_code == 200
    assert "contact_email" in response.context["form"].errors
    assert Customer.objects.count() == 1


def test_detail_shows_customer_tickets_and_history(client):
    ticket = TicketFactory(title="Imprimante HS")
    ticket.events.create(event_type="CREATED")
    client.force_login(UserFactory())
    response = client.get(reverse("customers:detail", args=[ticket.customer_id]))
    assert "Imprimante HS" in response.content.decode()
    assert len(response.context["events"]) == 1
