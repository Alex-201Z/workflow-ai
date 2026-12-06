"""AI use cases: ask for a suggestion, then let a human decide.

Rules applied here, in this order:
1. AI switched off (AI_PROVIDER=none): refuse early, the app works without it.
2. Same input already answered: reuse the stored suggestion (no new call).
3. Daily quota reached: refuse, so a bug or a loop cannot run away.
4. Call the provider, then validate its JSON with Pydantic.
5. Any failure (down, timeout, invalid JSON) becomes a FAILED suggestion
   instead of an exception: the ticket page keeps working.
6. Log metadata only (ticket id, model, latency, outcome), never the text.

Nothing in this module changes a ticket except review_classification(),
which runs only when a human clicks "accept".
"""

import hashlib
import json
import logging
import time

import pydantic
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from tickets import services as ticket_services
from tickets.models import Category, Ticket, TicketEvent

from . import prompts
from .models import AISuggestion
from .providers import AIProviderError, ai_enabled, get_provider
from .schemas import ClassificationResult, SummaryResult, classification_schema, summary_schema

logger = logging.getLogger("ai")

Kind = AISuggestion.Kind
Status = AISuggestion.Status


class AIDisabled(Exception):
    pass


class QuotaExceeded(Exception):
    pass


class AlreadyReviewed(ValidationError):
    pass


def calls_today() -> int:
    return AISuggestion.objects.filter(created_at__date=timezone.localdate()).count()


def quota_left() -> int:
    return max(settings.AI_DAILY_CALL_LIMIT - calls_today(), 0)


def _input_hash(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def _run(
    ticket: Ticket,
    kind: str,
    *,
    system: str,
    user: str,
    schema: dict,
    result_model: type[pydantic.BaseModel],
    context: dict | None,
    requested_by,
    force: bool,
) -> AISuggestion:
    if not ai_enabled():
        raise AIDisabled
    provider = get_provider()
    # The hash covers everything that influences the answer: a ticket edit,
    # a new category or another model produces a new hash, hence a new call.
    input_hash = _input_hash(kind, provider.name, provider.model_name, system, user)

    if not force:
        cached = (
            AISuggestion.objects.filter(ticket=ticket, kind=kind, input_hash=input_hash)
            .exclude(status=Status.FAILED)
            .first()
        )
        if cached:
            logger.info("ai cache hit kind=%s ticket=%s suggestion=%s", kind, ticket.pk, cached.pk)
            return cached

    if quota_left() <= 0:
        logger.warning("ai quota reached kind=%s ticket=%s", kind, ticket.pk)
        raise QuotaExceeded

    suggestion = AISuggestion(
        ticket=ticket,
        kind=kind,
        input_hash=input_hash,
        provider=provider.name,
        model_name=provider.model_name,
        requested_by=requested_by,
    )
    started = time.perf_counter()
    try:
        response = provider.complete_json(system=system, user=user, schema=schema)
        suggestion.input_tokens = response.input_tokens
        suggestion.output_tokens = response.output_tokens
        result = result_model.model_validate_json(response.content, context=context)
        suggestion.payload = result.model_dump()
    except AIProviderError as error:
        suggestion.status, suggestion.error_code = Status.FAILED, error.code
    except pydantic.ValidationError:
        # The model answered, but not what the schema requires.
        suggestion.status, suggestion.error_code = Status.FAILED, "invalid_output"
    suggestion.latency_ms = round((time.perf_counter() - started) * 1000)
    suggestion.save()

    log = logger.warning if suggestion.status == Status.FAILED else logger.info
    log(
        "ai call kind=%s ticket=%s provider=%s model=%s latency_ms=%s tokens=%s/%s "
        "status=%s error=%s",
        kind,
        ticket.pk,
        provider.name,
        provider.model_name,
        suggestion.latency_ms,
        suggestion.input_tokens,
        suggestion.output_tokens,
        suggestion.status,
        suggestion.error_code or "-",
    )
    return suggestion


def active_categories() -> dict[str, str]:
    return dict(Category.objects.filter(is_active=True).values_list("name", "description"))


def request_classification(ticket: Ticket, *, requested_by, force=False) -> AISuggestion:
    categories = active_categories()
    system, user = prompts.classification_messages(ticket, categories)
    return _run(
        ticket,
        Kind.CLASSIFICATION,
        system=system,
        user=user,
        schema=classification_schema(list(categories)),
        result_model=ClassificationResult,
        # Pydantic re-checks the category against the database list.
        context={"categories": list(categories)},
        requested_by=requested_by,
        force=force,
    )


def request_summary(ticket: Ticket, *, requested_by, force=False) -> AISuggestion:
    system, user = prompts.summary_messages(ticket)
    return _run(
        ticket,
        Kind.SUMMARY,
        system=system,
        user=user,
        schema=summary_schema(),
        result_model=SummaryResult,
        context=None,
        requested_by=requested_by,
        force=force,
    )


def summary_is_current(ticket: Ticket, summary: AISuggestion | None) -> bool:
    """True when the ticket has not changed since this summary was generated
    (same input hash): asking again would only return the stored answer."""
    if summary is None or summary.status == Status.FAILED or not ai_enabled():
        return False
    provider = get_provider()
    system, user = prompts.summary_messages(ticket)
    current = _input_hash(Kind.SUMMARY, provider.name, provider.model_name, system, user)
    return summary.input_hash == current


def latest(ticket: Ticket, kind: str) -> AISuggestion | None:
    return ticket.ai_suggestions.filter(kind=kind).select_related("reviewed_by").first()


@transaction.atomic
def review_classification(
    suggestion: AISuggestion, *, reviewer, accept: bool, category=None, priority=None
) -> AISuggestion:
    """The human decision. Only here does an AI proposal reach the ticket.

    `category` and `priority` are the values the reviewer submitted (the form
    is pre-filled with the AI proposal); if they differ from the proposal the
    suggestion is recorded as MODIFIED, which measures how often the AI is
    right.
    """
    suggestion = AISuggestion.objects.select_for_update().get(pk=suggestion.pk)
    if suggestion.kind != Kind.CLASSIFICATION:
        raise ValidationError(_("Seule une classification peut être appliquée."))
    if suggestion.status != Status.PENDING:
        raise AlreadyReviewed(_("Cette suggestion a déjà été traitée."))

    if accept:
        proposed_category = Category.objects.filter(name=suggestion.payload["category"]).first()
        proposed_priority = Ticket.Priority[suggestion.payload["priority"]]
        category = category or proposed_category
        priority = Ticket.Priority(priority or proposed_priority)
        if category is None:
            raise ValidationError(_("Choisissez une catégorie."))

        ticket = Ticket.objects.select_for_update().get(pk=suggestion.ticket_id)
        ticket_services.update_ticket(
            ticket, actor=reviewer, data={"category": category, "priority": priority}
        )
        modified = category != proposed_category or priority != proposed_priority
        suggestion.status = Status.MODIFIED if modified else Status.ACCEPTED
        TicketEvent.objects.create(
            ticket=ticket,
            actor=reviewer,
            event_type=TicketEvent.Type.AI_SUGGESTION_APPLIED,
            new_value=suggestion.status,  # a code, turned into a sentence by event_label
        )
    else:
        suggestion.status = Status.REJECTED

    suggestion.reviewed_by = reviewer
    suggestion.reviewed_at = timezone.now()
    suggestion.save(update_fields=["status", "reviewed_by", "reviewed_at"])
    logger.info(
        "ai review suggestion=%s ticket=%s decision=%s",
        suggestion.pk,
        suggestion.ticket_id,
        suggestion.status,
    )
    return suggestion
