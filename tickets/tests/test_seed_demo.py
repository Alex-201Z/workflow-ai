from io import StringIO

import pytest
from django.core.management import call_command

from accounts.models import User
from tickets.models import Ticket

pytestmark = pytest.mark.django_db


def run_seed(*args):
    out = StringIO()
    call_command("seed_demo", *args, stdout=out)
    return out.getvalue()


def test_seed_creates_one_account_per_role_and_coherent_tickets():
    run_seed()

    roles = set(User.objects.values_list("role", flat=True))
    assert roles == {"ADMIN", "MANAGER", "TECHNICIAN", "CLIENT"}
    assert Ticket.objects.count() == 18
    # Tickets left for the AI to classify.
    assert Ticket.objects.filter(status=Ticket.Status.NEW, category__isnull=True).count() == 4
    # Every ticket has at least its creation event.
    assert not Ticket.objects.filter(events__isnull=True).exists()
    # Demo accounts can log in with the documented password.
    assert User.objects.get(username="karim").check_password("demo-pass-2026")


def test_seed_refuses_to_run_twice_without_reset():
    run_seed()
    output = run_seed()
    assert "--reset" in output
    assert Ticket.objects.count() == 18


def test_seed_reset_reloads_the_same_dataset():
    run_seed()
    first = list(Ticket.objects.order_by("title").values_list("title", "status"))
    run_seed("--reset")
    second = list(Ticket.objects.order_by("title").values_list("title", "status"))
    assert first == second
