import pytest
from django.urls import reverse

from accounts.models import User
from accounts.tests.factories import ClientUserFactory, UserFactory
from tickets.tests.factories import TicketFactory

pytestmark = pytest.mark.django_db


# --- Authentication -------------------------------------------------------


def test_anonymous_user_is_sent_to_login_page(client):
    response = client.get(reverse("tickets:list"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("login"))


def test_login_page_is_public(client):
    assert client.get(reverse("login")).status_code == 200


def test_login_with_valid_credentials(client):
    UserFactory(username="karim", password="good-pass-123")
    response = client.post(reverse("login"), {"username": "karim", "password": "good-pass-123"})
    assert response.status_code == 302
    assert client.get(reverse("tickets:list")).status_code == 200


def test_login_with_wrong_password_is_refused(client):
    UserFactory(username="karim", password="good-pass-123")
    response = client.post(reverse("login"), {"username": "karim", "password": "wrong"})
    assert response.status_code == 200  # form displayed again with an error
    assert "_auth_user_id" not in client.session


def test_logout_refuses_get(client):
    # A GET logout could be triggered by an <img src> on a malicious page.
    client.force_login(UserFactory())
    assert client.get(reverse("logout")).status_code == 405
    assert client.post(reverse("logout")).status_code == 302


# --- Permission matrix: role x page -> expected HTTP status ---------------

ADMIN, MANAGER, TECH, CLIENT = "ADMIN", "MANAGER", "TECHNICIAN", "CLIENT"


@pytest.fixture
def scenario():
    """One ticket belonging to the logged-in client's company, one that does not."""
    own_client = ClientUserFactory()
    return {
        "own_client": own_client,
        "own_ticket": TicketFactory(customer=own_client.customer),
        "foreign_ticket": TicketFactory(),
    }


def login_as(client, role, scenario):
    user = scenario["own_client"] if role == CLIENT else UserFactory(role=role)
    client.force_login(user)
    return user


MATRIX = [
    # (url name, object, role, expected status)
    ("tickets:list", None, CLIENT, 200),
    ("tickets:list", None, TECH, 200),
    ("tickets:create", None, CLIENT, 200),
    ("tickets:create", None, TECH, 200),
    ("tickets:detail", "own_ticket", CLIENT, 200),
    ("tickets:detail", "foreign_ticket", CLIENT, 404),  # not 403: existence is not revealed
    ("tickets:detail", "foreign_ticket", TECH, 200),
    ("tickets:update", "own_ticket", CLIENT, 403),
    ("tickets:update", "own_ticket", TECH, 200),
    ("tickets:update", "own_ticket", MANAGER, 200),
    ("tickets:delete", "own_ticket", CLIENT, 403),
    ("tickets:delete", "own_ticket", TECH, 403),
    ("tickets:delete", "own_ticket", MANAGER, 403),
    ("tickets:delete", "own_ticket", ADMIN, 200),
    ("customers:list", None, CLIENT, 403),
    ("customers:list", None, TECH, 200),
    ("customers:detail", "customer", CLIENT, 403),
    ("customers:detail", "customer", TECH, 200),
    ("customers:create", None, TECH, 403),
    ("customers:create", None, MANAGER, 200),
    ("customers:create", None, ADMIN, 200),
    ("customers:update", "customer", TECH, 403),
    ("customers:update", "customer", MANAGER, 200),
]


@pytest.mark.parametrize(("url_name", "obj", "role", "expected"), MATRIX)
def test_permission_matrix(client, scenario, url_name, obj, role, expected):
    login_as(client, role, scenario)
    if obj == "customer":
        args = [scenario["own_ticket"].customer_id]
    elif obj:
        args = [scenario[obj].pk]
    else:
        args = []
    assert client.get(reverse(url_name, args=args)).status_code == expected


def test_every_role_has_a_row_in_the_matrix():
    assert {role for *_, role, _ in MATRIX} == set(User.Role.values)
