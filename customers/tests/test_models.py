import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from customers.tests.factories import CustomerFactory
from tickets.tests.factories import TicketFactory

pytestmark = pytest.mark.django_db


def test_customers_are_listed_by_name():
    CustomerFactory(name="Zeta")
    CustomerFactory(name="Alpha")
    from customers.models import Customer

    assert [c.name for c in Customer.objects.all()] == ["Alpha", "Zeta"]


def test_contact_email_is_unique():
    CustomerFactory(contact_email="dup@example.com")
    with pytest.raises(IntegrityError), transaction.atomic():
        CustomerFactory(contact_email="dup@example.com")


def test_customer_with_tickets_cannot_be_deleted():
    # on_delete=PROTECT: deleting the customer would orphan its tickets.
    ticket = TicketFactory()
    with pytest.raises(ProtectedError):
        ticket.customer.delete()
