import factory
from factory.django import DjangoModelFactory, Password

from accounts.models import User
from customers.tests.factories import CustomerFactory


class UserFactory(DjangoModelFactory):
    """A technician by default: the most common user in tests."""

    class Meta:
        model = User
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.LazyAttribute(lambda u: f"{u.username}@example.com")
    password = Password("test-pass-1234")
    role = User.Role.TECHNICIAN
    customer = None


class ClientUserFactory(UserFactory):
    role = User.Role.CLIENT
    customer = factory.SubFactory(CustomerFactory)
