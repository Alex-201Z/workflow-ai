"""Dashboard figures. One function = one SQL query, whatever the data volume.

The view calls these functions only; the template never runs a query by
itself (no lazy relation access in loops), so the page costs a fixed number
of queries: the dashboard test checks it.
"""

from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.db.models import Avg, Count, F, Q
from django.utils import timezone

from accounts.models import User
from ai.models import AISuggestion
from tickets.models import Ticket, TicketEvent

OPEN = Q(status__in=Ticket.OPEN_STATUSES)


def kpis(now=None) -> dict:
    """Headline numbers, computed in a single SELECT.

    Count(filter=...) becomes COUNT(*) FILTER (WHERE ...) in PostgreSQL: one
    pass over the table instead of one query per number.
    """
    now = now or timezone.now()
    week, month = now - timedelta(days=7), now - timedelta(days=30)
    return Ticket.objects.aggregate(
        open=Count("pk", filter=OPEN),
        unassigned=Count("pk", filter=OPEN & Q(assigned_to__isnull=True)),
        critical=Count("pk", filter=OPEN & Q(priority=Ticket.Priority.CRITICAL)),
        unclassified=Count("pk", filter=OPEN & Q(category__isnull=True)),
        created_week=Count("pk", filter=Q(created_at__gte=week)),
        resolved_week=Count("pk", filter=Q(resolved_at__gte=week)),
        # DateTime - DateTime is an SQL interval; Avg returns a timedelta.
        avg_resolution=Avg(F("resolved_at") - F("created_at"), filter=Q(resolved_at__gte=month)),
    )


def by_status() -> list[dict]:
    counts = dict(Ticket.objects.values_list("status").annotate(n=Count("pk")).order_by("status"))
    # Every status is listed, even at zero, in the business order.
    return [
        {"code": code, "label": label, "count": counts.get(code, 0)}
        for code, label in Ticket.Status.choices
    ]


def open_by_category() -> list[dict]:
    rows = (
        Ticket.objects.filter(OPEN)
        .values("category_id", "category__name")
        .annotate(count=Count("pk"))
        .order_by("-count", "category__name")
    )
    return [
        {"id": r["category_id"], "label": r["category__name"], "count": r["count"]} for r in rows
    ]


def technician_workload() -> list[User]:
    open_assigned = Q(assigned_tickets__status__in=Ticket.OPEN_STATUSES)
    return list(
        User.objects.filter(role=User.Role.TECHNICIAN, is_active=True)
        .annotate(
            open_count=Count("assigned_tickets", filter=open_assigned),
            critical_count=Count(
                "assigned_tickets",
                filter=open_assigned & Q(assigned_tickets__priority=Ticket.Priority.CRITICAL),
            ),
        )
        .order_by("-open_count", "first_name")
    )


# Raw SQL on purpose: the ORM cannot produce the days that have no ticket.
# generate_series (PostgreSQL) builds the calendar, the LEFT JOIN fills it.
# Values are passed as parameters (%s), never formatted into the string:
# the database driver escapes them, so no SQL injection is possible.
CREATED_PER_DAY_SQL = """
    SELECT day::date AS day, COUNT(t.id) AS count
    FROM generate_series(
        (now() AT TIME ZONE %(tz)s)::date - (%(days)s::int - 1),
        (now() AT TIME ZONE %(tz)s)::date,
        interval '1 day'
    ) AS day
    LEFT JOIN tickets_ticket AS t
        ON (t.created_at AT TIME ZONE %(tz)s)::date = day::date
        -- also bound the raw column, so an index on created_at can be used
        AND t.created_at >= now() - make_interval(days => %(days)s::int + 1)
    GROUP BY day
    ORDER BY day
"""


def created_per_day(days: int = 30) -> list[dict]:
    with connection.cursor() as cursor:
        cursor.execute(CREATED_PER_DAY_SQL, {"tz": settings.TIME_ZONE, "days": days})
        return [{"day": day, "count": count} for day, count in cursor.fetchall()]


def ai_stats(now=None) -> dict:
    """How the AI is used and how often humans agree with it (30 days)."""
    since = (now or timezone.now()) - timedelta(days=30)
    status, classification = AISuggestion.Status, Q(kind=AISuggestion.Kind.CLASSIFICATION)
    stats = AISuggestion.objects.filter(created_at__gte=since).aggregate(
        calls=Count("pk"),
        failed=Count("pk", filter=Q(status=status.FAILED)),
        avg_latency_ms=Avg("latency_ms", filter=~Q(status=status.FAILED)),
        pending=Count("pk", filter=classification & Q(status=status.PENDING)),
        accepted=Count("pk", filter=classification & Q(status=status.ACCEPTED)),
        modified=Count("pk", filter=classification & Q(status=status.MODIFIED)),
        rejected=Count("pk", filter=classification & Q(status=status.REJECTED)),
    )
    reviewed = stats["accepted"] + stats["modified"] + stats["rejected"]
    stats["reviewed"] = reviewed
    for key in ("accepted", "modified", "rejected"):
        stats[f"{key}_pct"] = round(100 * stats[key] / reviewed) if reviewed else None
    return stats


def recent_events(limit: int = 8) -> list[TicketEvent]:
    return list(TicketEvent.objects.select_related("actor", "ticket")[:limit])
