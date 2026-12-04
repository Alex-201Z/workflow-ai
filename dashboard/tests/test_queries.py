from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import User
from accounts.tests.factories import UserFactory
from ai.models import AISuggestion
from dashboard import queries
from dashboard.templatetags.dashboard_tags import bar_pct, short_duration
from tickets.models import Ticket
from tickets.tests.factories import CategoryFactory, TicketFactory

pytestmark = pytest.mark.django_db

S, P = Ticket.Status, Ticket.Priority


def resolved(**kwargs):
    return TicketFactory(status=S.RESOLVED, resolved_at=timezone.now(), **kwargs)


def test_kpis():
    tech, cat = UserFactory(), CategoryFactory()
    now = timezone.now()
    TicketFactory(priority=P.CRITICAL)  # open, critical, unassigned, unclassified
    TicketFactory(assigned_to=tech, category=cat, status=S.IN_PROGRESS)
    resolved(created_at=now - timedelta(hours=2), category=cat)
    TicketFactory(created_at=now - timedelta(days=10), category=cat, assigned_to=tech)

    k = queries.kpis(now)

    assert k["open"] == 3
    assert k["critical"] == 1
    assert k["unassigned"] == 1
    assert k["unclassified"] == 1
    assert k["created_week"] == 3
    assert k["resolved_week"] == 1
    assert abs(k["avg_resolution"] - timedelta(hours=2)) < timedelta(minutes=1)


def test_kpis_on_empty_database():
    k = queries.kpis()
    assert k["open"] == 0
    assert k["avg_resolution"] is None


def test_by_status_lists_every_status_in_business_order():
    TicketFactory(status=S.PENDING)
    rows = queries.by_status()
    assert [r["code"] for r in rows] == S.values
    assert {r["code"]: r["count"] for r in rows}[S.PENDING] == 1
    assert {r["code"]: r["count"] for r in rows}[S.CLOSED] == 0


def test_open_by_category_ignores_closed_tickets_and_keeps_unclassified():
    network = CategoryFactory(name="Réseau")
    TicketFactory.create_batch(2, category=network)
    resolved(category=network)
    TicketFactory(category=None)

    rows = queries.open_by_category()

    assert rows == [
        {"id": network.pk, "label": "Réseau", "count": 2},
        {"id": None, "label": None, "count": 1},
    ]


def test_workload_counts_open_assigned_tickets_of_active_technicians():
    busy, idle = UserFactory(first_name="Karim"), UserFactory(first_name="Julie")
    UserFactory(role=User.Role.MANAGER)
    TicketFactory.create_batch(2, assigned_to=busy)
    TicketFactory(assigned_to=busy, priority=P.CRITICAL)
    resolved(assigned_to=busy)  # closed work does not count

    rows = queries.technician_workload()

    assert [(t.first_name, t.open_count, t.critical_count) for t in rows] == [
        ("Karim", 3, 1),
        ("Julie", 0, 0),
    ]
    assert idle in rows


def test_created_per_day_fills_empty_days_and_uses_local_dates():
    today = timezone.localdate()
    TicketFactory()  # now
    TicketFactory(created_at=timezone.now() - timedelta(days=3))
    TicketFactory(created_at=timezone.now() - timedelta(days=45))  # outside the window
    # 00:30 in Paris is still the previous day in UTC: it must count for "today".
    TicketFactory(created_at=timezone.localtime().replace(hour=0, minute=30))

    rows = queries.created_per_day(30)

    assert len(rows) == 30
    assert rows[-1]["day"] == today
    assert rows[0]["day"] == today - timedelta(days=29)
    assert rows[-1]["count"] == 2
    assert rows[-4]["count"] == 1
    assert sum(r["count"] for r in rows) == 3


def test_ai_stats_rates():
    ticket = TicketFactory()
    kind, status = AISuggestion.Kind, AISuggestion.Status
    for s, latency in [
        (status.ACCEPTED, 1000),
        (status.ACCEPTED, 3000),
        (status.MODIFIED, 2000),
        (status.REJECTED, 2000),
        (status.FAILED, 30000),  # a timeout must not inflate the latency
        (status.PENDING, 2000),
    ]:
        AISuggestion.objects.create(
            ticket=ticket,
            kind=kind.CLASSIFICATION,
            status=s,
            latency_ms=latency,
            input_hash="x" * 64,
            provider="fake",
        )

    stats = queries.ai_stats()

    assert stats["calls"] == 6
    assert stats["failed"] == 1
    assert stats["avg_latency_ms"] == 2000
    assert stats["reviewed"] == 4
    assert (stats["accepted_pct"], stats["modified_pct"], stats["rejected_pct"]) == (50, 25, 25)
    assert stats["pending"] == 1


def test_bar_pct_and_duration_filters():
    assert bar_pct(0, 10) == 0
    assert bar_pct(5, 10) == 50
    assert bar_pct(1, 1000) == 2  # a non-zero bar stays visible
    assert bar_pct(3, 0) == 0
    assert short_duration(None) == "—"
    assert short_duration(timedelta(hours=3, minutes=44)) == "3 h 44 min"
    assert short_duration(timedelta(days=1, hours=4, minutes=5)) == "1 j 4 h"
