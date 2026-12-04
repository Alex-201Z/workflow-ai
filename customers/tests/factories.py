import factory
from factory.django import DjangoModelFactory

from customers.models import Customer


class CustomerFactory(DjangoModelFactory):
    class Meta:
        model = Customer

    name = factory.Sequence(lambda n: f"Entreprise {n}")
    contact_email = factory.Sequence(lambda n: f"contact{n}@example.com")
