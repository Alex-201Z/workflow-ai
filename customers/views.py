from django.contrib import messages
from django.db.models import Count, Q
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from accounts.permissions import (
    PermissionRequiredMixin,
    can_manage_customers,
    can_view_customers,
)
from common.views import QuerystringMixin
from tickets.models import Ticket, TicketEvent

from .forms import CustomerForm
from .models import Customer


class CustomerListView(PermissionRequiredMixin, QuerystringMixin, ListView):
    permission = staticmethod(can_view_customers)
    paginate_by = 20

    def get_queryset(self):
        # One SQL query with a GROUP BY: the counts are computed by PostgreSQL,
        # not by looping over each customer's tickets in Python.
        # Explicit order_by: Django ignores Meta.ordering in GROUP BY queries,
        # and pagination needs a stable order.
        queryset = Customer.objects.annotate(
            ticket_count=Count("tickets"),
            open_ticket_count=Count("tickets", filter=Q(tickets__status__in=Ticket.OPEN_STATUSES)),
        ).order_by("name")
        search = self.request.GET.get("q", "").strip()
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(contact_email__icontains=search)
            )
        return queryset


class CustomerDetailView(PermissionRequiredMixin, DetailView):
    permission = staticmethod(can_view_customers)
    model = Customer

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        customer = self.object
        context["tickets"] = customer.tickets.select_related("assigned_to", "category")
        context["users"] = customer.users.filter(is_active=True)
        context["events"] = (
            TicketEvent.objects.filter(ticket__customer=customer)
            .select_related("ticket", "actor")
            .order_by("-created_at")[:15]
        )
        return context


class CustomerCreateView(PermissionRequiredMixin, CreateView):
    permission = staticmethod(can_manage_customers)
    model = Customer
    form_class = CustomerForm

    def get_success_url(self):
        messages.success(self.request, _("Client créé."))
        return reverse("customers:detail", args=[self.object.pk])


class CustomerUpdateView(PermissionRequiredMixin, UpdateView):
    permission = staticmethod(can_manage_customers)
    model = Customer
    form_class = CustomerForm

    def get_success_url(self):
        messages.success(self.request, _("Client mis à jour."))
        return reverse("customers:detail", args=[self.object.pk])
