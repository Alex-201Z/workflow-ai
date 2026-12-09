from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from accounts.models import User
from tickets.models import Comment, Intervention, Ticket, TicketEvent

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
    # Tickets left to classify by the support team.
    assert Ticket.objects.filter(status=Ticket.Status.NEW, category__isnull=True).count() == 4
    # Every ticket has at least its creation event.
    assert not Ticket.objects.filter(events__isnull=True).exists()
    # Demo accounts can log in with the documented password.
    assert User.objects.get(username="karim").check_password("demo-pass-2026")


def test_seed_dates_nothing_in_the_future():
    # Found while rehearsing the demo: a ticket created a few hours ago had its
    # replayed comments and intervention dated after "now", at the top of the
    # dashboard's recent activity.
    run_seed()
    now = timezone.now()

    assert not TicketEvent.objects.filter(created_at__gt=now).exists()
    assert not Comment.objects.filter(created_at__gt=now).exists()
    assert not Intervention.objects.filter(created_at__gt=now).exists()
    assert not Intervention.objects.filter(ended_at__gt=now).exists()
    assert not Ticket.objects.filter(resolved_at__gt=now).exists()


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
