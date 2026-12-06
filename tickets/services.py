"""Business operations on tickets.

Views stay thin: they validate input with a form, then call one of these
functions. Each function runs in a transaction, so a ticket change and its
history line are saved together or not at all.
"""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import Comment, Intervention, Ticket, TicketEvent

Status = Ticket.Status

# --- Status workflow (a small state machine) --------------------------------
# For each status, the statuses the support team may move a ticket to.
STAFF_TRANSITIONS = {
    Status.NEW: {Status.IN_PROGRESS, Status.PENDING, Status.CLOSED},
    Status.PENDING: {Status.IN_PROGRESS, Status.RESOLVED, Status.CLOSED},
    Status.IN_PROGRESS: {Status.PENDING, Status.RESOLVED},
    Status.RESOLVED: {Status.CLOSED, Status.IN_PROGRESS},  # IN_PROGRESS = reopen
    Status.CLOSED: set(),  # final state
}
# A client may only confirm a resolution or say the problem is still there.
CLIENT_TRANSITIONS = {
    Status.RESOLVED: {Status.CLOSED, Status.IN_PROGRESS},
}


class InvalidTransition(ValidationError):
    pass


def allowed_transitions(ticket: Ticket, user) -> list[str]:
    table = CLIENT_TRANSITIONS if user.is_client else STAFF_TRANSITIONS
    allowed = table.get(ticket.status, set())
    # Keep the business order of the Status enum for display.
    return [status for status in Status.values if status in allowed]


@transaction.atomic
def create_ticket(
    *, author, title, description, customer=None, category=None, priority=None, tags=()
) -> Ticket:
    if author.is_client:
        # Never trusted from the request: a client always opens tickets
        # for their own company, whatever the submitted data says.
        customer = author.customer
    ticket = Ticket.objects.create(
        title=title,
        description=description,
        customer=customer,
        created_by=author,
        category=category,
        priority=priority or Ticket.Priority.MEDIUM,
    )
    if tags:
        ticket.tags.set(tags)
    TicketEvent.objects.create(ticket=ticket, actor=author, event_type=TicketEvent.Type.CREATED)
    return ticket


def _as_history_value(field, value) -> str:
    if value is None:
        return ""
    if field == "priority":
        return str(int(value))  # stored as a code, displayed with its label
    return str(value)  # category name, technician full name


@transaction.atomic
def update_ticket(ticket: Ticket, *, actor, data: dict) -> list[TicketEvent]:
    """Apply validated changes and write one history line per tracked change.

    `ticket` must be the version currently in the database: it is compared
    with `data` to know what actually changed.
    """
    tracked = {
        "priority": TicketEvent.Type.PRIORITY_CHANGED,
        "category": TicketEvent.Type.CATEGORY_CHANGED,
        "assigned_to": TicketEvent.Type.ASSIGNED,
    }
    events = []
    for field, event_type in tracked.items():
        if field not in data:
            continue
        old, new = getattr(ticket, field), data[field]
        if old != new:
            events.append(
                TicketEvent(
                    ticket=ticket,
                    actor=actor,
                    event_type=event_type,
                    old_value=_as_history_value(field, old),
                    new_value=_as_history_value(field, new),
                )
            )
            setattr(ticket, field, new)

    for field in ("title", "description"):
        if field in data:
            setattr(ticket, field, data[field])
    ticket.save()
    if "tags" in data:
        ticket.tags.set(data["tags"])

    TicketEvent.objects.bulk_create(events)  # one INSERT for all history lines
    return events


def _locked(ticket: Ticket) -> Ticket:
    """Re-read the ticket with SELECT ... FOR UPDATE.

    Two technicians clicking at the same time are served one after the
    other, and each decision is taken on the status really stored in the
    database, not on what the page displayed a minute ago.
    """
    return Ticket.objects.select_for_update().get(pk=ticket.pk)


def _set_status(ticket: Ticket, new_status: str, actor) -> None:
    TicketEvent.objects.create(
        ticket=ticket,
        actor=actor,
        event_type=TicketEvent.Type.STATUS_CHANGED,
        old_value=ticket.status,
        new_value=new_status,
    )
    if new_status in (Status.RESOLVED, Status.CLOSED):
        ticket.resolved_at = ticket.resolved_at or timezone.now()
    else:
        ticket.resolved_at = None  # reopened: the previous resolution no longer holds
    ticket.status = new_status
    ticket.save(update_fields=["status", "resolved_at", "updated_at"])


@transaction.atomic
def change_status(ticket: Ticket, new_status: str, *, actor) -> Ticket:
    if new_status not in Status.values:
        raise InvalidTransition(_("Statut inconnu."))
    ticket = _locked(ticket)
    if new_status not in allowed_transitions(ticket, actor):
        raise InvalidTransition(
            _("Passage de « %(old)s » à « %(new)s » non autorisé.")
            % {"old": ticket.get_status_display(), "new": Status(new_status).label}
        )
    _set_status(ticket, new_status, actor)
    return ticket


@transaction.atomic
def take_ticket(ticket: Ticket, *, technician) -> Ticket:
    """'Prendre en charge': assign the ticket to me and start working on it."""
    if not technician.is_staff_member:
        raise PermissionDenied
    ticket = _locked(ticket)
    if not ticket.is_open:
        raise InvalidTransition(_("Ce ticket est déjà résolu ou fermé."))
    if ticket.assigned_to_id != technician.pk:
        TicketEvent.objects.create(
            ticket=ticket,
            actor=technician,
            event_type=TicketEvent.Type.ASSIGNED,
            old_value=str(ticket.assigned_to or ""),
            new_value=str(technician),
        )
        ticket.assigned_to = technician
        ticket.save(update_fields=["assigned_to", "updated_at"])
    if ticket.status != Status.IN_PROGRESS:
        _set_status(ticket, Status.IN_PROGRESS, technician)
    return ticket


# --- Comments and interventions --------------------------------------------


@transaction.atomic
def add_comment(ticket: Ticket, *, author, body: str, is_internal: bool = False) -> Comment:
    ticket = _locked(ticket)
    if ticket.status == Status.CLOSED:
        raise InvalidTransition(_("Ce ticket est fermé : il n'accepte plus de commentaires."))
    if author.is_client:
        is_internal = False  # never trusted from the request
    comment = Comment.objects.create(
        ticket=ticket, author=author, body=body, is_internal=is_internal
    )
    if not is_internal:
        # Internal notes leave no trace in the history the client can read.
        TicketEvent.objects.create(
            ticket=ticket, actor=author, event_type=TicketEvent.Type.COMMENTED
        )
    if author.is_client and ticket.status == Status.PENDING:
        # "En attente" means waiting for the client: their answer resumes the work.
        _set_status(ticket, Status.IN_PROGRESS, author)
    return comment


def _ensure_not_closed(ticket: Ticket) -> None:
    if ticket.status == Status.CLOSED:
        raise InvalidTransition(_("Ce ticket est fermé : il n'accepte plus de modification."))


@transaction.atomic
def add_intervention(ticket: Ticket, *, technician, author, **fields) -> Intervention:
    ticket = _locked(ticket)
    _ensure_not_closed(ticket)  # a closed ticket is read-only, as for comments
    intervention = Intervention.objects.create(ticket=ticket, technician=technician, **fields)
    TicketEvent.objects.create(
        ticket=ticket,
        actor=author,
        event_type=TicketEvent.Type.INTERVENTION_ADDED,
        new_value=str(technician),
    )
    return intervention


@transaction.atomic
def complete_intervention(intervention: Intervention, *, actor) -> Intervention:
    # Same lock order as everywhere else: the ticket first, then the row.
    _ensure_not_closed(_locked(intervention.ticket))
    intervention = Intervention.objects.select_for_update().get(pk=intervention.pk)
    if intervention.status == Intervention.Status.DONE:
        return intervention
    now = timezone.now()
    intervention.started_at = intervention.started_at or now
    # Keep the end time the technician entered; only fill it when missing.
    intervention.ended_at = intervention.ended_at or max(now, intervention.started_at)
    intervention.status = Intervention.Status.DONE
    intervention.save(update_fields=["status", "started_at", "ended_at", "updated_at"])
    return intervention
