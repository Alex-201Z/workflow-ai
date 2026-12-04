from django import template
from django.utils.html import format_html
from django.utils.translation import gettext as _

from tickets.models import Ticket, TicketEvent

register = template.Library()

STATUS_STYLES = {
    Ticket.Status.NEW: "bg-sky-50 text-sky-800 ring-sky-200",
    Ticket.Status.PENDING: "bg-amber-50 text-amber-800 ring-amber-200",
    Ticket.Status.IN_PROGRESS: "bg-indigo-50 text-indigo-800 ring-indigo-200",
    Ticket.Status.RESOLVED: "bg-emerald-50 text-emerald-800 ring-emerald-200",
    Ticket.Status.CLOSED: "bg-slate-100 text-slate-600 ring-slate-200",
}
PRIORITY_STYLES = {
    Ticket.Priority.LOW: "bg-slate-50 text-slate-600 ring-slate-200",
    Ticket.Priority.MEDIUM: "bg-sky-50 text-sky-700 ring-sky-200",
    Ticket.Priority.HIGH: "bg-orange-50 text-orange-800 ring-orange-200",
    Ticket.Priority.CRITICAL: "bg-red-50 text-red-700 ring-red-300",
}


@register.simple_tag
def status_badge(ticket):
    return format_html(
        '<span class="badge {}">{}</span>',
        STATUS_STYLES.get(ticket.status, ""),
        ticket.get_status_display(),
    )


@register.simple_tag
def priority_badge(ticket):
    return format_html(
        '<span class="badge {}">{}</span>',
        PRIORITY_STYLES.get(ticket.priority, ""),
        ticket.get_priority_display(),
    )


def _status_label(code):
    return Ticket.Status(code).label if code in Ticket.Status.values else code


def _priority_label(code):
    try:
        return Ticket.Priority(int(code)).label
    except (TypeError, ValueError):
        return code


@register.simple_tag
def event_label(event):
    """Human sentence for one history line (values are stored as codes)."""
    t = TicketEvent.Type
    match event.event_type:
        case t.CREATED:
            return _("Ticket créé")
        case t.STATUS_CHANGED:
            return _("Statut : %(old)s → %(new)s") % {
                "old": _status_label(event.old_value),
                "new": _status_label(event.new_value),
            }
        case t.PRIORITY_CHANGED:
            return _("Priorité : %(old)s → %(new)s") % {
                "old": _priority_label(event.old_value),
                "new": _priority_label(event.new_value),
            }
        case t.CATEGORY_CHANGED:
            return _("Catégorie : %(old)s → %(new)s") % {
                "old": event.old_value or "—",
                "new": event.new_value or "—",
            }
        case t.ASSIGNED:
            if event.new_value:
                return _("Assigné à %(name)s") % {"name": event.new_value}
            return _("Assignation retirée")
        case t.AI_SUGGESTION_APPLIED:
            if event.new_value == "MODIFIED":
                return _("Classification IA validée avec corrections")
            return _("Classification IA validée")
        case _:
            return event.get_event_type_display()
