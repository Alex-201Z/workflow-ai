from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class AISuggestion(models.Model):
    """A proposal made by the AI about a ticket, waiting for a human decision.

    The AI never writes to the ticket. It writes here; a technician then
    accepts, modifies or rejects the proposal. The table doubles as the AI
    call log: it stores metadata (provider, latency, tokens, error code)
    but never the prompt, which contains customer data.
    """

    class Kind(models.TextChoices):
        CLASSIFICATION = "CLASSIFICATION", _("Classification")
        SUMMARY = "SUMMARY", _("Résumé")
        DIAGNOSIS = "DIAGNOSIS", _("Pistes de diagnostic")

    class Status(models.TextChoices):
        PENDING = "PENDING", _("En attente de validation")
        ACCEPTED = "ACCEPTED", _("Acceptée")
        MODIFIED = "MODIFIED", _("Acceptée avec modifications")
        REJECTED = "REJECTED", _("Rejetée")
        FAILED = "FAILED", _("Échec")

    ticket = models.ForeignKey(
        "tickets.Ticket", on_delete=models.CASCADE, related_name="ai_suggestions"
    )
    kind = models.CharField(_("type"), max_length=20, choices=Kind.choices)
    status = models.CharField(
        _("statut"), max_length=20, choices=Status.choices, default=Status.PENDING
    )
    # PostgreSQL stores JSONField as JSONB: binary, indexable, queryable by key.
    payload = models.JSONField(_("contenu validé"), default=dict, blank=True)
    # SHA-256 of the input: the same ticket text is never sent twice.
    input_hash = models.CharField(_("empreinte de l'entrée"), max_length=64, db_index=True)
    provider = models.CharField(_("fournisseur"), max_length=50)
    model_name = models.CharField(_("modèle"), max_length=100, blank=True)
    latency_ms = models.PositiveIntegerField(_("latence (ms)"), null=True, blank=True)
    input_tokens = models.PositiveIntegerField(_("jetons en entrée"), null=True, blank=True)
    output_tokens = models.PositiveIntegerField(_("jetons en sortie"), null=True, blank=True)
    error_code = models.CharField(_("code d'erreur"), max_length=50, blank=True)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("demandée par"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("validée par"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    reviewed_at = models.DateTimeField(_("validée le"), null=True, blank=True)
    created_at = models.DateTimeField(_("créée le"), default=timezone.now, editable=False)

    class Meta:
        verbose_name = _("suggestion IA")
        verbose_name_plural = _("suggestions IA")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["ticket", "kind", "-created_at"], name="aisugg_ticket_kind_idx"),
            models.Index(fields=["-created_at"], name="aisugg_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} #{self.ticket_id} ({self.get_status_display()})"

    CONFIDENCE_LABELS = {"LOW": _("faible"), "MEDIUM": _("moyenne"), "HIGH": _("élevée")}
    ERROR_LABELS = {
        "timeout": _("le modèle a mis trop de temps à répondre"),
        "unavailable": _("le modèle est injoignable"),
        "bad_response": _("réponse illisible"),
        "invalid_output": _("réponse non conforme au format attendu"),
    }

    @property
    def error_label(self) -> str:
        return self.ERROR_LABELS.get(self.error_code, _("erreur du fournisseur"))

    @property
    def priority_label(self) -> str:
        from tickets.models import Ticket

        code = self.payload.get("priority", "")
        return Ticket.Priority[code].label if code in Ticket.Priority.names else code

    @property
    def confidence_label(self) -> str:
        code = self.payload.get("confidence", "")
        return self.CONFIDENCE_LABELS.get(code, code)
