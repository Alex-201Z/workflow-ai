from datetime import timedelta

import pytest
from django.contrib.auth.models import AnonymousUser
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.tests.factories import ClientUserFactory, UserFactory
from tickets.models import Comment, Intervention, Ticket, TicketEvent
from tickets.tests.factories import (
    CommentFactory,
    InterventionFactory,
    TagFactory,
    TicketFactory,
)

pytestmark = pytest.mark.django_db


# --- Ticket ---------------------------------------------------------------


def test_new_ticket_defaults():
    ticket = TicketFactory()
    assert ticket.status == Ticket.Status.NEW
    assert ticket.priority == Ticket.Priority.MEDIUM
    assert ticket.category is None
    assert ticket.is_open


def test_priority_sorts_in_business_order():
    for priority in [Ticket.Priority.MEDIUM, Ticket.Priority.CRITICAL, Ticket.Priority.LOW]:
        TicketFactory(priority=priority)
    ordered = list(Ticket.objects.order_by("-priority").values_list("priority", flat=True))
    assert ordered == [Ticket.Priority.CRITICAL, Ticket.Priority.MEDIUM, Ticket.Priority.LOW]


def test_database_rejects_resolved_ticket_without_resolution_date():
    with pytest.raises(IntegrityError), transaction.atomic():
        TicketFactory(status=Ticket.Status.RESOLVED, resolved_at=None)


def test_resolved_ticket_with_resolution_date_is_accepted():
    ticket = TicketFactory(status=Ticket.Status.RESOLVED, resolved_at=timezone.now())
    assert not ticket.is_open


def test_tags_many_to_many_works_both_ways():
    vpn, wifi = TagFactory(name="vpn"), TagFactory(name="wifi")
    first, second = TicketFactory(), TicketFactory()
    first.tags.add(vpn, wifi)
    second.tags.add(vpn)

    assert set(first.tags.values_list("name", flat=True)) == {"vpn", "wifi"}
    assert vpn.tickets.count() == 2  # reverse side of the relation
    assert Ticket.objects.filter(tags__name="wifi").get() == first


def test_open_queryset_excludes_resolved_and_closed():
    open_ticket = TicketFactory(status=Ticket.Status.IN_PROGRESS)
    TicketFactory(status=Ticket.Status.CLOSED, resolved_at=timezone.now())
    assert list(Ticket.objects.open()) == [open_ticket]


# --- Visibility: the single permission entry point for tickets ------------


def test_client_only_sees_tickets_of_their_customer():
    mine = TicketFactory()
    TicketFactory()  # another customer's ticket
    client_user = ClientUserFactory(customer=mine.customer)
    assert list(Ticket.objects.visible_to(client_user)) == [mine]


def test_staff_sees_all_tickets():
    TicketFactory.create_batch(3)
    assert Ticket.objects.visible_to(UserFactory()).count() == 3


def test_anonymous_sees_nothing():
    TicketFactory()
    assert not Ticket.objects.visible_to(AnonymousUser()).exists()


# --- Cascade and history --------------------------------------------------


def test_deleting_a_ticket_deletes_its_comments_interventions_and_events():
    ticket = TicketFactory()
    CommentFactory(ticket=ticket)
    InterventionFactory(ticket=ticket)
    TicketEvent.objects.create(ticket=ticket, event_type=TicketEvent.Type.CREATED)

    ticket.delete()

    assert not Comment.objects.exists()
    assert not Intervention.objects.exists()
    assert not TicketEvent.objects.exists()


def test_history_survives_when_its_author_is_deleted():
    ticket = TicketFactory()
    author = UserFactory()
    event = TicketEvent.objects.create(
        ticket=ticket, actor=author, event_type=TicketEvent.Type.STATUS_CHANGED
    )
    author.delete()
    event.refresh_from_db()
    assert event.actor is None  # on_delete=SET_NULL


def test_ticket_assignee_can_be_removed_without_losing_the_ticket():
    technician = UserFactory()
    ticket = TicketFactory(assigned_to=technician)
    technician.delete()
    ticket.refresh_from_db()
    assert ticket.assigned_to is None


# --- Intervention constraints ---------------------------------------------


def test_database_rejects_intervention_ending_before_it_starts():
    start = timezone.now()
    with pytest.raises(IntegrityError), transaction.atomic():
        InterventionFactory(started_at=start, ended_at=start - timedelta(hours=1))


def test_database_rejects_done_intervention_without_end_date():
    with pytest.raises(IntegrityError), transaction.atomic():
        InterventionFactory(status=Intervention.Status.DONE, ended_at=None)


def test_intervention_duration():
    start = timezone.now()
    intervention = InterventionFactory(started_at=start, ended_at=start + timedelta(minutes=45))
    assert intervention.duration == timedelta(minutes=45)
