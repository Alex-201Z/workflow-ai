import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

from accounts.tests.factories import ClientUserFactory, UserFactory
from customers.tests.factories import CustomerFactory

User = get_user_model()

pytestmark = pytest.mark.django_db


def test_custom_user_model_is_used():
    assert User._meta.label == "accounts.User"


def test_new_user_is_a_client_by_default():
    customer = CustomerFactory()
    user = User.objects.create_user(username="alice", password="s3cret-pass", customer=customer)
    assert user.role == User.Role.CLIENT
    assert user.is_client
    assert not user.is_staff_member


@pytest.mark.parametrize("role", ["ADMIN", "MANAGER", "TECHNICIAN"])
def test_support_roles_are_staff_members(role):
    user = UserFactory(role=role)
    assert user.is_staff_member
    assert not user.is_client


def test_password_is_hashed_not_stored_in_clear():
    user = UserFactory(password="s3cret-pass")
    assert user.password != "s3cret-pass"
    assert user.check_password("s3cret-pass")


def test_superuser_is_an_admin_without_customer():
    user = User.objects.create_superuser(username="root", password="s3cret-pass")
    assert user.role == User.Role.ADMIN
    assert user.customer is None


def test_database_rejects_client_without_customer():
    # The CHECK constraint lives in PostgreSQL: even code that bypasses
    # Django forms cannot store an inconsistent user.
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user(username="orphan", password="x", role=User.Role.CLIENT)


def test_database_rejects_technician_attached_to_customer():
    with pytest.raises(IntegrityError), transaction.atomic():
        UserFactory(role=User.Role.TECHNICIAN, customer=CustomerFactory())


def test_client_users_are_reachable_from_their_customer():
    client_user = ClientUserFactory()
    assert list(client_user.customer.users.all()) == [client_user]


def test_home_page_requires_login(client):
    response = client.get("/")
    assert response.status_code == 302
    assert response.url.startswith("/accounts/login/")
