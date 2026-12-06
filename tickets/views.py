from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from accounts.permissions import (
    PermissionRequiredMixin,
    can_delete_ticket,
    can_edit_ticket,
    can_manage_interventions,
    can_see_internal_notes,
    can_take_ticket,
)
from common.views import QuerystringMixin

from . import services
from .forms import (
    ClientTicketForm,
    CommentForm,
    InterventionForm,
    StaffTicketCreateForm,
    TicketFilterForm,
    TicketUpdateForm,
)
from .models import Intervention, Ticket


def ticket_panels(request, ticket, *, comment_form=None, intervention_form=None) -> dict:
    """Context shared by the detail page and the HTMX fragments that refresh it."""
    user = request.user
    comments = ticket.comments.select_related("author")
    if not can_see_internal_notes(user):
        comments = comments.filter(is_internal=False)
    # A closed ticket is read-only: no intervention form, no "Terminer" button.
    staff = can_manage_interventions(user) and ticket.status != Ticket.Status.CLOSED
    if staff and intervention_form is None:
        intervention_form = InterventionForm(
            initial={"technician": user if can_take_ticket(user) else None}
        )
    return {
        "ticket": ticket,
        "comments": comments,
        "interventions": ticket.interventions.select_related("technician"),
        "events": ticket.events.select_related("actor"),
        "comment_form": comment_form or CommentForm(user=user),
        "intervention_form": intervention_form if staff else None,
        "can_comment": ticket.status != Ticket.Status.CLOSED,
        "transitions": [
            (status, Ticket.Status(status).label)
            for status in services.allowed_transitions(ticket, user)
        ],
    }


def is_htmx(request) -> bool:
    return bool(request.headers.get("HX-Request"))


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
        context.update(ticket_panels(self.request, self.object))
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


# --- Workflow actions ---------------------------------------------------------
# Small function-based views: one POST, one service call, then either a
# redirect (classic form, Post/Redirect/Get) or an HTML fragment (HTMX).


def _visible_ticket(request, pk) -> Ticket:
    return get_object_or_404(Ticket.objects.visible_to(request.user), pk=pk)


@require_POST
def change_status(request, pk):
    ticket = _visible_ticket(request, pk)
    try:
        ticket = services.change_status(ticket, request.POST.get("status", ""), actor=request.user)
    except services.InvalidTransition as error:
        messages.error(request, error.message)
    else:
        messages.success(request, _("Statut : %(s)s.") % {"s": ticket.get_status_display()})
    return redirect("tickets:detail", pk=pk)


@require_POST
def take_ticket(request, pk):
    if not can_take_ticket(request.user):
        raise PermissionDenied
    ticket = _visible_ticket(request, pk)
    try:
        services.take_ticket(ticket, technician=request.user)
    except services.InvalidTransition as error:
        messages.error(request, error.message)
    else:
        messages.success(request, _("Vous avez pris en charge ce ticket."))
    return redirect("tickets:detail", pk=pk)


@require_POST
def add_comment(request, pk):
    ticket = _visible_ticket(request, pk)
    form = CommentForm(request.POST, user=request.user)
    if form.is_valid():
        try:
            services.add_comment(
                ticket,
                author=request.user,
                body=form.cleaned_data["body"],
                is_internal=form.cleaned_data.get("is_internal", False),
            )
        except services.InvalidTransition as error:
            form.add_error(None, error)
        else:
            form = None  # success: show an empty form
            ticket.refresh_from_db()  # the status may have changed
    if not is_htmx(request):
        if form is not None:
            messages.error(request, _("Le commentaire n'a pas pu être ajouté."))
        return redirect("tickets:detail", pk=pk)
    context = ticket_panels(request, ticket, comment_form=form)
    return render(request, "tickets/partials/comments_response.html", context)


@require_POST
def add_intervention(request, pk):
    if not can_manage_interventions(request.user):
        raise PermissionDenied
    ticket = _visible_ticket(request, pk)
    form = InterventionForm(request.POST)
    if form.is_valid():
        data = dict(form.cleaned_data)
        try:
            services.add_intervention(
                ticket, technician=data.pop("technician"), author=request.user, **data
            )
        except services.InvalidTransition as error:
            form.add_error(None, error)
        else:
            form = None
    if not is_htmx(request):
        if form is not None:
            messages.error(request, _("L'intervention n'a pas pu être enregistrée."))
        return redirect("tickets:detail", pk=pk)
    context = ticket_panels(request, ticket, intervention_form=form)
    return render(request, "tickets/partials/interventions_response.html", context)


@require_POST
def complete_intervention(request, pk):
    if not can_manage_interventions(request.user):
        raise PermissionDenied
    intervention = get_object_or_404(
        Intervention.objects.filter(ticket__in=Ticket.objects.visible_to(request.user)), pk=pk
    )
    try:
        services.complete_intervention(intervention, actor=request.user)
    except services.InvalidTransition as error:
        messages.error(request, error.message)
    if not is_htmx(request):
        return redirect("tickets:detail", pk=intervention.ticket_id)
    context = ticket_panels(request, intervention.ticket)
    return render(request, "tickets/partials/interventions_response.html", context)
