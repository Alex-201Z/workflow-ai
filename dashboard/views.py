from urllib.parse import urlencode

from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.views.generic import TemplateView

from accounts.permissions import PermissionRequiredMixin, can_view_dashboard

from . import queries


def home(request):
    """Staff land on the dashboard, clients on their own tickets."""
    return redirect("dashboard:index" if can_view_dashboard(request.user) else "tickets:list")


def tickets_url(**filters) -> str:
    """Link to the ticket list with the matching filters: every bar is clickable."""
    return f"{reverse('tickets:list')}?{urlencode(filters)}"


def _max(rows, key):
    return max((row[key] for row in rows), default=0)


class DashboardView(PermissionRequiredMixin, TemplateView):
    permission = staticmethod(can_view_dashboard)
    template_name = "dashboard/index.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()

        statuses = queries.by_status()
        for row in statuses:
            row["url"] = tickets_url(status=row["code"])

        categories = queries.open_by_category()
        for row in categories:
            row["url"] = tickets_url(status="OPEN", category=row["id"]) if row["id"] else ""

        workload = [
            {
                "label": tech.get_full_name() or tech.username,
                "count": tech.open_count,
                "critical": tech.critical_count,
                "url": tickets_url(status="OPEN", assigned_to=tech.pk),
            }
            for tech in queries.technician_workload()
        ]

        per_day = queries.created_per_day(30)
        context.update(
            now=timezone.localtime(now),
            kpis=queries.kpis(now),
            statuses=statuses,
            status_max=_max(statuses, "count"),
            categories=categories,
            category_max=_max(categories, "count"),
            workload=workload,
            workload_max=_max(workload, "count"),
            per_day=per_day,
            per_day_max=_max(per_day, "count"),
            per_day_total=sum(d["count"] for d in per_day),
            ai=queries.ai_stats(now),
            events=queries.recent_events(),
            urls={
                "open": tickets_url(status="OPEN"),
                "critical": tickets_url(status="OPEN", priority=4),
            },
        )
        return context
