import pytest
from django.urls import reverse

from accounts.models import User
from accounts.tests.factories import ClientUserFactory, UserFactory
from customers.tests.factories import CustomerFactory
from tickets.models import Ticket, TicketEvent
from tickets.tests.factories import CategoryFactory, CommentFactory, TicketFactory

pytestmark = pytest.mark.django_db


# --- List, filters, HTMX --------------------------------------------------


def test_client_list_shows_only_their_company_tickets(client):
    mine = TicketFactory(title="Mon imprimante")
    TicketFactory(title="Ticket d'un autre client")
    client.force_login(ClientUserFactory(customer=mine.customer))

    content = client.get(reverse("tickets:list")).content.decode()

    assert "Mon imprimante" in content
    assert "autre client" not in content


def test_filters_combine_search_status_and_priority(client):
    TicketFactory(title="VPN en panne", priority=Ticket.Priority.HIGH)
    TicketFactory(title="VPN lent", priority=Ticket.Priority.LOW)
    TicketFactory(title="Écran noir", priority=Ticket.Priority.HIGH)
    client.force_login(UserFactory())

    response = client.get(reverse("tickets:list"), {"q": "vpn", "status": "OPEN", "priority": 3})

    titles = [t.title for t in response.context["object_list"]]
    assert titles == ["VPN en panne"]


def test_htmx_request_receives_only_the_results_fragment(client):
    TicketFactory()
    client.force_login(UserFactory())
    response = client.get(reverse("tickets:list"), headers={"HX-Request": "true"})
    content = response.content.decode()
    assert "<html" not in content
    assert "<table" in content


def test_list_query_count_does_not_grow_with_tickets(client, django_assert_max_num_queries):
    # Without select_related, each row would add queries for customer,
    # category and technician (the "N+1 queries" problem).
    TicketFactory.create_batch(15, assigned_to=UserFactory(), category=CategoryFactory())
    client.force_login(UserFactory())
    with django_assert_max_num_queries(12):
        client.get(reverse("tickets:list"))


# --- Create ---------------------------------------------------------------


def test_client_creates_a_ticket_for_their_own_company_only(client):
    client_user = ClientUserFactory()
    other_customer = CustomerFactory()
    client.force_login(client_user)

    response = client.post(
        reverse("tickets:create"),
        # A tampered request trying to file the ticket under another company:
        {"title": "Wi-Fi coupé", "description": "Plus de Wi-Fi.", "customer": other_customer.pk},
    )

    ticket = Ticket.objects.get()
    assert response.status_code == 302
    assert ticket.customer == client_user.customer
    assert ticket.created_by == client_user
    assert ticket.events.get().event_type == TicketEvent.Type.CREATED


def test_staff_creates_a_ticket_for_any_customer(client):
    customer, category = CustomerFactory(), CategoryFactory()
    client.force_login(UserFactory(role=User.Role.MANAGER))
    client.post(
        reverse("tickets:create"),
        {
            "customer": customer.pk,
            "title": "Serveur arrêté",
            "description": "Le serveur ne répond plus.",
            "category": category.pk,
            "priority": Ticket.Priority.CRITICAL,
        },
    )
    ticket = Ticket.objects.get()
    assert (ticket.customer, ticket.category, ticket.priority) == (
        customer,
        category,
        Ticket.Priority.CRITICAL,
    )


def test_ticket_creation_requires_a_title(client):
    client.force_login(ClientUserFactory())
    response = client.post(reverse("tickets:create"), {"title": "", "description": "x"})
    assert response.status_code == 200
    assert not Ticket.objects.exists()


# --- Detail ---------------------------------------------------------------


def test_internal_notes_are_hidden_from_clients(client):
    ticket = TicketFactory()
    CommentFactory(ticket=ticket, body="Réponse visible")
    CommentFactory(ticket=ticket, body="Secret interne", is_internal=True)

    client.force_login(ClientUserFactory(customer=ticket.customer))
    content = client.get(reverse("tickets:detail", args=[ticket.pk])).content.decode()
    assert "Réponse visible" in content
    assert "Secret interne" not in content

    client.force_login(UserFactory())
    content = client.get(reverse("tickets:detail", args=[ticket.pk])).content.decode()
    assert "Secret interne" in content


# --- Update and delete ----------------------------------------------------


def test_update_records_history_for_changed_fields(client):
    technician = UserFactory(first_name="Julie", last_name="Moreau")
    ticket = TicketFactory(priority=Ticket.Priority.MEDIUM)
    client.force_login(UserFactory(role=User.Role.MANAGER))

    client.post(
        reverse("tickets:update", args=[ticket.pk]),
        {
            "title": ticket.title,
            "description": ticket.description,
            "priority": Ticket.Priority.HIGH,
            "assigned_to": technician.pk,
        },
    )

    ticket.refresh_from_db()
    assert ticket.priority == Ticket.Priority.HIGH
    assert ticket.assigned_to == technician
    events = {e.event_type: e for e in ticket.events.all()}
    assert set(events) == {TicketEvent.Type.PRIORITY_CHANGED, TicketEvent.Type.ASSIGNED}
    assert events[TicketEvent.Type.ASSIGNED].new_value == "Julie Moreau"


def test_only_technicians_can_be_assigned(client):
    ticket = TicketFactory()
    manager = UserFactory(role=User.Role.MANAGER)
    client.force_login(manager)
    response = client.post(
        reverse("tickets:update", args=[ticket.pk]),
        {
            "title": ticket.title,
            "description": ticket.description,
            "priority": ticket.priority,
            "assigned_to": manager.pk,
        },
    )
    assert response.status_code == 200  # form re-displayed with an error
    assert "assigned_to" in response.context["form"].errors


def test_admin_deletes_a_ticket(client):
    ticket = TicketFactory()
    client.force_login(UserFactory(role=User.Role.ADMIN))
    response = client.post(reverse("tickets:delete", args=[ticket.pk]))
    assert response.status_code == 302
    assert not Ticket.objects.exists()


def test_technician_cannot_delete_even_with_a_forged_post(client):
    ticket = TicketFactory()
    client.force_login(UserFactory(role=User.Role.TECHNICIAN))
    assert client.post(reverse("tickets:delete", args=[ticket.pk])).status_code == 403
    assert Ticket.objects.exists()
