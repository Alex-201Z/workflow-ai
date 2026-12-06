"""The AI panel of the ticket page (staff only).

The panel is loaded separately from the page (hx-trigger="load"): if the
model is slow or down, the ticket itself is already displayed and usable.
"""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from accounts.permissions import can_use_ai
from tickets.models import Ticket
from tickets.views import is_htmx

from . import services
from .forms import ClassificationReviewForm
from .models import AISuggestion
from .providers import ai_enabled

Kind, Status = AISuggestion.Kind, AISuggestion.Status


def _ai_ticket(request, pk) -> Ticket:
    if not can_use_ai(request.user):
        raise PermissionDenied
    return get_object_or_404(Ticket.objects.visible_to(request.user), pk=pk)


def _render_panel(request, ticket, *, error=None, review_form=None, auto_classify=False):
    classification = services.latest(ticket, Kind.CLASSIFICATION)
    if (
        review_form is None
        and classification is not None
        and classification.status == Status.PENDING
    ):
        review_form = ClassificationReviewForm.for_suggestion(classification)
    summary = services.latest(ticket, Kind.SUMMARY)
    context = {
        "ticket": ticket,
        "ai_on": ai_enabled(),
        "classification": classification,
        "summary": summary,
        "summary_current": services.summary_is_current(ticket, summary),
        "review_form": review_form,
        "error": error,
        "quota_left": services.quota_left(),
        "auto_classify": auto_classify,
    }
    return render(request, "ai/panel.html", context)


@require_GET
def panel(request, pk):
    ticket = _ai_ticket(request, pk)
    # Propose a classification on its own only once: for an unclassified
    # ticket that never had a suggestion. Everything else is a button.
    auto = (
        ai_enabled()
        and ticket.category_id is None
        and not ticket.ai_suggestions.filter(kind=Kind.CLASSIFICATION).exists()
        and services.quota_left() > 0
    )
    return _render_panel(request, ticket, auto_classify=auto)


def _request(request, pk, service):
    ticket = _ai_ticket(request, pk)
    error = None
    # "force" skips the cache: used by "Proposer à nouveau" after a rejection.
    force = request.POST.get("force") == "1"
    try:
        suggestion = service(ticket, requested_by=request.user, force=force)
    except services.AIDisabled:
        error = _("L'assistant IA est désactivé (mode sans IA).")
    except services.QuotaExceeded:
        error = _("Quota quotidien d'appels IA atteint. Réessayez demain.")
    else:
        # A failure is explained inside the panel itself; the banner would repeat it.
        if suggestion.status == Status.FAILED and not is_htmx(request):
            error = _("L'IA n'a pas pu répondre. Le ticket reste utilisable normalement.")
    if not is_htmx(request):
        if error:
            messages.error(request, error)
        return redirect("tickets:detail", pk=pk)
    return _render_panel(request, ticket, error=error)


@require_POST
def classify(request, pk):
    return _request(request, pk, services.request_classification)


@require_POST
def summarize(request, pk):
    return _request(request, pk, services.request_summary)


@require_POST
def review(request, pk):
    """Accept (possibly modified) or reject a classification. pk = suggestion."""
    if not can_use_ai(request.user):
        raise PermissionDenied
    suggestion = get_object_or_404(
        AISuggestion.objects.filter(ticket__in=Ticket.objects.visible_to(request.user)), pk=pk
    )
    ticket = suggestion.ticket
    accept = request.POST.get("decision") == "accept"
    fields = {}
    if accept:
        form = ClassificationReviewForm(request.POST, prefix=f"s{suggestion.pk}")
        if not form.is_valid():
            if is_htmx(request):
                return _render_panel(request, ticket, review_form=form)
            messages.error(request, _("Vérifiez la catégorie et la priorité."))
            return redirect("tickets:detail", pk=ticket.pk)
        fields = form.cleaned_data

    try:
        suggestion = services.review_classification(
            suggestion, reviewer=request.user, accept=accept, **fields
        )
    except ValidationError as error:
        messages.error(request, error.messages[0])
    else:
        if accept:
            messages.success(request, _("Classification appliquée au ticket."))
        else:
            messages.info(request, _("Suggestion rejetée : le ticket n'a pas été modifié."))

    if is_htmx(request):
        # Category and priority are shown in several places of the page:
        # reloading it is simpler and safer than patching each fragment.
        response = HttpResponse(status=204)
        response["HX-Refresh"] = "true"
        return response
    return redirect("tickets:detail", pk=ticket.pk)
