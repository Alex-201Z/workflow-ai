import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from accounts.models import User
from accounts.tests.factories import ClientUserFactory, UserFactory
from tickets.tests.factories import CategoryFactory, TicketFactory

pytestmark = pytest.mark.django_db
URL = reverse("dashboard:index")


@pytest.mark.parametrize("role", [User.Role.TECHNICIAN, User.Role.MANAGER, User.Role.ADMIN])
def test_staff_lands_on_dashboard(client, role):
    client.force_login(UserFactory(role=role))
    assert client.get("/").url == URL
    assert client.get(URL).status_code == 200


def test_client_lands_on_tickets_and_cannot_open_dashboard(client):
    client.force_login(ClientUserFactory())
    assert client.get("/").url == reverse("tickets:list")
    assert client.get(URL).status_code == 403


def test_bars_link_to_the_filtered_ticket_list(client):
    tech, cat = UserFactory(), CategoryFactory()
    TicketFactory(assigned_to=tech, category=cat)
    client.force_login(tech)

    content = client.get(URL).content.decode()

    assert f"/tickets/?status=OPEN&amp;category={cat.pk}" in content
    assert f"/tickets/?status=OPEN&amp;assigned_to={tech.pk}" in content
    assert "/tickets/?status=OPEN&amp;priority=4" in content


def test_number_of_queries_does_not_grow_with_data(client):
    """No N+1: 2 or 40 tickets, the page runs the same number of queries."""
    tech = UserFactory()
    client.force_login(tech)

    def count_queries():
        with CaptureQueriesContext(connection) as ctx:
            assert client.get(URL).status_code == 200
        return len(ctx.captured_queries)

    TicketFactory.create_batch(2, assigned_to=tech)
    few = count_queries()
    TicketFactory.create_batch(38, assigned_to=UserFactory(), category=CategoryFactory())
    many = count_queries()

    assert few == many
    assert many <= 12
