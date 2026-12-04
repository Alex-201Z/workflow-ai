from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext as _
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from accounts.permissions import (
    PermissionRequiredMixin,
    can_delete_ticket,
    can_edit_ticket,
    can_see_internal_notes,
)
from common.views import QuerystringMixin

from . import services
from .forms import ClientTicketForm, StaffTicketCreateForm, TicketFilterForm, TicketUpdateForm
from .models import Ticket


class VisibleTicketMixin:
    """Every ticket view starts from the tickets the user is allowed to see.

    A ticket outside that set does not exist for the user: 404, not 403,
    so we do not even confirm that the ticket number exists.
    """

    def get_queryset(self):
        return Ticket.objects.visible_to(self.request.user)

    def get_object(self, queryset=None):
        return get_object_or_404(self.get_queryset(), pk=self.kwargs["pk"])


class TicketListView(VisibleTicketMixin, QuerystringMixin, ListView):
    paginate_by = 15
    template_name = "tickets/ticket_list.html"

    def get_queryset(self):
        # select_related turns 3 extra queries per row into SQL JOINs.
        queryset = (
            super()
            .get_queryset()
            .select_related("customer", "assigned_to", "category")
            .order_by("-created_at")
        )
        self.filter_form = TicketFilterForm(self.request.GET or None, user=self.request.user)
        return self.filter_form.filter(queryset)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["filter_form"] = self.filter_form
        return context

    def get_template_names(self):
        # HTMX asks only for the results block when a filter changes.
        if self.request.headers.get("HX-Request"):
            return ["tickets/_ticket_results.html"]
        return [self.template_name]


class TicketDetailView(VisibleTicketMixin, DetailView):
    template_name = "tickets/ticket_detail.html"
    context_object_name = "ticket"

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .select_related("customer", "created_by", "assigned_to", "category")
            .prefetch_related("tags")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        ticket = self.object
        comments = ticket.comments.select_related("author")
        if not can_see_internal_notes(self.request.user):
            comments = comments.filter(is_internal=False)
        context["comments"] = comments
        context["interventions"] = ticket.interventions.select_related("technician")
        context["events"] = ticket.events.select_related("actor")
        return context


class TicketCreateView(CreateView):
    template_name = "tickets/ticket_form.html"

    def get_form_class(self):
        return ClientTicketForm if self.request.user.is_client else StaffTicketCreateForm

    def form_valid(self, form):
        data = form.cleaned_data
        self.object = services.create_ticket(
            author=self.request.user,
            title=data["title"],
            description=data["description"],
            customer=data.get("customer"),
            category=data.get("category"),
            priority=data.get("priority"),
            tags=data.get("tags", ()),
        )
        messages.success(
            self.request, _("Demande enregistrée sous le numéro #%(id)s.") % {"id": self.object.pk}
        )
        # Not super().form_valid(): it would call form.save() and create the ticket twice.
        return HttpResponseRedirect(self.get_success_url())

    def get_success_url(self):
        return reverse("tickets:detail", args=[self.object.pk])


class TicketUpdateView(PermissionRequiredMixin, VisibleTicketMixin, UpdateView):
    permission = staticmethod(can_edit_ticket)
    form_class = TicketUpdateForm
    template_name = "tickets/ticket_form.html"
    context_object_name = "ticket"

    def form_valid(self, form):
        # The form has already copied the new values onto self.object;
        # reload the stored version so the service can see what changed.
        stored = Ticket.objects.get(pk=self.object.pk)
        services.update_ticket(stored, actor=self.request.user, data=form.cleaned_data)
        messages.success(self.request, _("Ticket mis à jour."))
        return HttpResponseRedirect(self.get_success_url())

    def get_success_url(self):
        return reverse("tickets:detail", args=[self.object.pk])


class TicketDeleteView(PermissionRequiredMixin, VisibleTicketMixin, DeleteView):
    permission = staticmethod(can_delete_ticket)
    template_name = "tickets/ticket_confirm_delete.html"
    context_object_name = "ticket"
    success_url = reverse_lazy("tickets:list")

    def form_valid(self, form):
        messages.success(self.request, _("Ticket #%(id)s supprimé.") % {"id": self.object.pk})
        return super().form_valid(form)
