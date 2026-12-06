from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.tests.factories import ClientUserFactory, UserFactory
from tickets import services
from tickets.models import Comment, Intervention, Ticket, TicketEvent
from tickets.tests.factories import InterventionFactory, TicketFactory

pytestmark = pytest.mark.django_db
S = Ticket.Status


def resolved(**kwargs):
    return TicketFactory(status=S.RESOLVED, resolved_at=timezone.now(), **kwargs)


# --- State machine ----------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "target", "allowed"),
    [
        (S.NEW, S.IN_PROGRESS, True),
        (S.NEW, S.RESOLVED, False),  # cannot resolve what nobody looked at
        (S.IN_PROGRESS, S.RESOLVED, True),
        (S.IN_PROGRESS, S.CLOSED, False),
        (S.RESOLVED, S.IN_PROGRESS, True),  # reopen
        (S.CLOSED, S.IN_PROGRESS, False),  # final state
    ],
)
def test_staff_transitions(start, target, allowed):
    extra = {"resolved_at": timezone.now()} if start in (S.RESOLVED, S.CLOSED) else {}
    ticket = TicketFactory(status=start, **extra)
    if allowed:
        assert services.change_status(ticket, target, actor=UserFactory()).status == target
    else:
        with pytest.raises(services.InvalidTransition):
            services.change_status(ticket, target, actor=UserFactory())


def test_unknown_status_is_rejected_cleanly():
    with pytest.raises(services.InvalidTransition):
        services.change_status(TicketFactory(), "HACKED", actor=UserFactory())


def test_resolution_date_is_set_then_cleared_on_reopen():
    ticket = TicketFactory(status=S.IN_PROGRESS)
    tech = UserFactory()
    ticket = services.change_status(ticket, S.RESOLVED, actor=tech)
    assert ticket.resolved_at is not None
    ticket = services.change_status(ticket, S.IN_PROGRESS, actor=tech)
    assert ticket.resolved_at is None


def test_status_change_is_written_to_history():
    ticket = TicketFactory()
    services.change_status(ticket, S.IN_PROGRESS, actor=UserFactory())
    event = TicketEvent.objects.get()
    assert (event.event_type, event.old_value, event.new_value) == (
        TicketEvent.Type.STATUS_CHANGED,
        "NEW",
        "IN_PROGRESS",
    )


def test_decision_uses_the_stored_status_not_a_stale_copy():
    # The page showed NEW, but meanwhile a colleague closed the ticket.
    stale = TicketFactory()
    Ticket.objects.filter(pk=stale.pk).update(status=S.CLOSED, resolved_at=timezone.now())
    with pytest.raises(services.InvalidTransition):
        services.change_status(stale, S.IN_PROGRESS, actor=UserFactory())


def test_client_can_only_confirm_or_reopen_a_resolved_ticket():
    client_user = ClientUserFactory()
    assert services.allowed_transitions(TicketFactory(), client_user) == []
    assert services.allowed_transitions(resolved(), client_user) == [S.IN_PROGRESS, S.CLOSED]


# --- Take, comments, interventions ----------------------------------------


def test_take_ticket_assigns_and_starts_work():
    tech = UserFactory(first_name="Karim", last_name="Benali")
    ticket = services.take_ticket(TicketFactory(), technician=tech)
    assert (ticket.assigned_to, ticket.status) == (tech, S.IN_PROGRESS)
    assert set(ticket.events.values_list("event_type", flat=True)) == {
        TicketEvent.Type.ASSIGNED,
        TicketEvent.Type.STATUS_CHANGED,
    }


def test_client_reply_resumes_a_pending_ticket():
    ticket = TicketFactory(status=S.PENDING)
    client_user = ClientUserFactory(customer=ticket.customer)
    services.add_comment(ticket, author=client_user, body="Voici l'information demandée.")
    ticket.refresh_from_db()
    assert ticket.status == S.IN_PROGRESS


def test_client_cannot_write_an_internal_note():
    ticket = TicketFactory()
    client_user = ClientUserFactory(customer=ticket.customer)
    comment = services.add_comment(ticket, author=client_user, body="x", is_internal=True)
    assert comment.is_internal is False


def test_internal_note_leaves_no_trace_in_client_visible_history():
    ticket = TicketFactory()
    services.add_comment(ticket, author=UserFactory(), body="Client difficile", is_internal=True)
    assert not ticket.events.exists()


def test_closed_ticket_refuses_comments():
    ticket = TicketFactory(status=S.CLOSED, resolved_at=timezone.now())
    with pytest.raises(services.InvalidTransition):
        services.add_comment(ticket, author=UserFactory(), body="x")


def test_complete_intervention_sets_end_date():
    intervention = InterventionFactory(started_at=timezone.now() - timedelta(hours=1))
    intervention = services.complete_intervention(intervention, actor=UserFactory())
    assert intervention.status == Intervention.Status.DONE
    assert intervention.ended_at >= intervention.started_at


def test_complete_intervention_keeps_the_end_time_entered():
    # Audit F3: 10:00 -> 11:30 used to become 10:00 -> now (12 h 18 shown).
    start = timezone.now() - timedelta(days=1)
    end = start + timedelta(minutes=90)
    intervention = InterventionFactory(started_at=start, ended_at=end)

    intervention = services.complete_intervention(intervention, actor=UserFactory())

    assert intervention.ended_at == end
    assert intervention.duration == timedelta(minutes=90)


def test_closed_ticket_refuses_new_and_completed_interventions():
    # Audit F2: a closed ticket is read-only, as it already was for comments.
    ticket = TicketFactory(status=S.CLOSED, resolved_at=timezone.now())
    running = InterventionFactory(ticket=ticket)
    tech = UserFactory()

    with pytest.raises(services.InvalidTransition):
        services.add_intervention(ticket, technician=tech, author=tech, description="x")
    with pytest.raises(services.InvalidTransition):
        services.complete_intervention(running, actor=tech)
    running.refresh_from_db()
    assert running.status != Intervention.Status.DONE
    assert ticket.interventions.count() == 1


def test_closed_ticket_page_offers_no_intervention_form(client):
    ticket = TicketFactory(status=S.CLOSED, resolved_at=timezone.now())
    InterventionFactory(ticket=ticket)
    client.force_login(UserFactory())

    content = client.get(reverse("tickets:detail", args=[ticket.pk])).content.decode()

    assert reverse("tickets:add_intervention", args=[ticket.pk]) not in content
    assert "Terminer" not in content


# --- HTTP layer -------------------------------------------------------------


def test_client_closes_their_resolved_ticket_through_the_page(client):
    ticket = resolved()
    client.force_login(ClientUserFactory(customer=ticket.customer))
    response = client.post(reverse("tickets:change_status", args=[ticket.pk]), {"status": "CLOSED"})
    ticket.refresh_from_db()
    assert response.status_code == 302
    assert ticket.status == S.CLOSED


def test_forbidden_transition_shows_an_error_and_changes_nothing(client):
    ticket = TicketFactory()
    client.force_login(UserFactory())
    response = client.post(
        reverse("tickets:change_status", args=[ticket.pk]), {"status": "RESOLVED"}, follow=True
    )
    ticket.refresh_from_db()
    assert ticket.status == S.NEW
    assert "non autorisé" in response.content.decode()


def test_status_action_requires_post(client):
    ticket = TicketFactory()
    client.force_login(UserFactory())
    assert client.get(reverse("tickets:change_status", args=[ticket.pk])).status_code == 405


def test_client_cannot_act_on_another_company_ticket(client):
    foreign = resolved()
    client.force_login(ClientUserFactory())
    response = client.post(
        reverse("tickets:change_status", args=[foreign.pk]), {"status": "CLOSED"}
    )
    assert response.status_code == 404


def test_htmx_comment_returns_panel_and_out_of_band_history(client):
    ticket = TicketFactory()
    client.force_login(UserFactory())
    response = client.post(
        reverse("tickets:add_comment", args=[ticket.pk]),
        {"body": "Je regarde."},
        headers={"HX-Request": "true"},
    )
    content = response.content.decode()
    assert response.status_code == 200
    assert 'id="comments-panel"' in content
    assert 'id="history-panel" class="card p-5" hx-swap-oob="true"' in content
    assert Comment.objects.filter(ticket=ticket, body="Je regarde.").exists()


def test_empty_comment_is_refused_with_the_form_error(client):
    ticket = TicketFactory()
    client.force_login(UserFactory())
    response = client.post(
        reverse("tickets:add_comment", args=[ticket.pk]),
        {"body": ""},
        headers={"HX-Request": "true"},
    )
    assert response.context["comment_form"].errors
    assert not Comment.objects.exists()


def test_intervention_form_reports_end_before_start(client):
    ticket = TicketFactory()
    tech = UserFactory()
    client.force_login(tech)
    response = client.post(
        reverse("tickets:add_intervention", args=[ticket.pk]),
        {
            "technician": tech.pk,
            "description": "Test",
            "status": "DONE",
            "started_at": "2026-12-04T10:00",
            "ended_at": "2026-12-04T09:00",
        },
        headers={"HX-Request": "true"},
    )
    # The CHECK constraint is evaluated by the form before reaching PostgreSQL.
    assert "La fin doit être postérieure au début." in response.content.decode()
    assert not Intervention.objects.exists()


def test_client_cannot_add_an_intervention(client):
    ticket = TicketFactory()
    client.force_login(ClientUserFactory(customer=ticket.customer))
    response = client.post(reverse("tickets:add_intervention", args=[ticket.pk]), {})
    assert response.status_code == 403


def test_manager_cannot_use_take_button(client):
    ticket = TicketFactory()
    client.force_login(UserFactory(role=User.Role.MANAGER))
    assert client.post(reverse("tickets:take", args=[ticket.pk])).status_code == 403
