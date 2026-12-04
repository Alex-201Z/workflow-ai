"""Business operations on tickets.

Views stay thin: they validate input with a form, then call one of these
functions. Each function runs in a transaction, so a ticket change and its
history line are saved together or not at all.
"""

from django.db import transaction

from .models import Ticket, TicketEvent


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
