from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Category(models.Model):
    """Type of problem (hardware, network…). Proposed by the AI, validated by a human."""

    name = models.CharField(_("nom"), max_length=100, unique=True)
    description = models.TextField(_("description"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("catégorie")
        verbose_name_plural = _("catégories")
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Tag(models.Model):
    """Free label; linked to tickets through a many-to-many relation."""

    name = models.CharField(_("nom"), max_length=50, unique=True)

    class Meta:
        verbose_name = _("étiquette")
        verbose_name_plural = _("étiquettes")
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class TicketQuerySet(models.QuerySet):
    def visible_to(self, user):
        """The single place deciding which tickets a user may see.

        Every view starts from this queryset, so a client typing the URL of
        another customer's ticket gets a 404 instead of the ticket.
        """
        if not user.is_authenticated:
            return self.none()
        if user.is_client:
            return self.filter(customer_id=user.customer_id)
        return self

    def open(self):
        return self.filter(status__in=Ticket.OPEN_STATUSES)


class Ticket(models.Model):
    class Status(models.TextChoices):
        NEW = "NEW", _("Nouveau")
        PENDING = "PENDING", _("En attente")
        IN_PROGRESS = "IN_PROGRESS", _("En cours")
        RESOLVED = "RESOLVED", _("Résolu")
        CLOSED = "CLOSED", _("Fermé")

    class Priority(models.IntegerChoices):
        # Integers so that ORDER BY priority gives the business order;
        # with text values CRITICAL < HIGH < LOW < MEDIUM (alphabetical).
        LOW = 1, _("Basse")
        MEDIUM = 2, _("Moyenne")
        HIGH = 3, _("Haute")
        CRITICAL = 4, _("Critique")

    OPEN_STATUSES = (Status.NEW, Status.PENDING, Status.IN_PROGRESS)

    title = models.CharField(_("titre"), max_length=200)
    description = models.TextField(_("description"))
    customer = models.ForeignKey(
        "customers.Customer",
        verbose_name=_("client"),
        on_delete=models.PROTECT,  # a customer with tickets cannot be deleted
        related_name="tickets",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("créé par"),
        on_delete=models.PROTECT,
        related_name="created_tickets",
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("technicien assigné"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,  # the ticket survives its technician
        related_name="assigned_tickets",
    )
    category = models.ForeignKey(
        Category,
        verbose_name=_("catégorie"),
        null=True,  # empty until a human (or an accepted AI suggestion) sets it
        blank=True,
        on_delete=models.PROTECT,
        related_name="tickets",
    )
    priority = models.PositiveSmallIntegerField(
        _("priorité"), choices=Priority.choices, default=Priority.MEDIUM
    )
    status = models.CharField(
        _("statut"), max_length=20, choices=Status.choices, default=Status.NEW
    )
    tags = models.ManyToManyField(
        Tag, verbose_name=_("étiquettes"), blank=True, related_name="tickets"
    )
    created_at = models.DateTimeField(_("créé le"), default=timezone.now, editable=False)
    updated_at = models.DateTimeField(_("modifié le"), auto_now=True)
    resolved_at = models.DateTimeField(_("résolu le"), null=True, blank=True)

    objects = TicketQuerySet.as_manager()

    class Meta:
        verbose_name = _("ticket")
        verbose_name_plural = _("tickets")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"], name="ticket_status_idx"),
            models.Index(fields=["customer", "status"], name="ticket_customer_status_idx"),
            models.Index(fields=["assigned_to", "status"], name="ticket_assignee_status_idx"),
            models.Index(fields=["-created_at"], name="ticket_created_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=["NEW", "PENDING", "IN_PROGRESS"])
                | Q(resolved_at__isnull=False),
                name="ticket_resolved_has_resolved_at",
                violation_error_message=_(
                    "Un ticket résolu ou fermé doit avoir une date de résolution."
                ),
            ),
        ]

    def __str__(self) -> str:
        return f"#{self.pk} {self.title}"

    @property
    def is_open(self) -> bool:
        return self.status in self.OPEN_STATUSES


class Comment(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("auteur"),
        on_delete=models.PROTECT,
        related_name="comments",
    )
    body = models.TextField(_("message"))
    is_internal = models.BooleanField(
        _("note interne"),
        default=False,
        help_text=_("Visible uniquement par l'équipe support, jamais par le client."),
    )
    created_at = models.DateTimeField(_("créé le"), default=timezone.now, editable=False)

    class Meta:
        verbose_name = _("commentaire")
        verbose_name_plural = _("commentaires")
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.author} sur #{self.ticket_id}"


class TicketEvent(models.Model):
    """One line of history. The single source for the ticket timeline,
    the customer history and the dashboard's recent activity."""

    class Type(models.TextChoices):
        CREATED = "CREATED", _("Création")
        STATUS_CHANGED = "STATUS_CHANGED", _("Changement de statut")
        PRIORITY_CHANGED = "PRIORITY_CHANGED", _("Changement de priorité")
        CATEGORY_CHANGED = "CATEGORY_CHANGED", _("Changement de catégorie")
        ASSIGNED = "ASSIGNED", _("Assignation")
        COMMENTED = "COMMENTED", _("Commentaire")
        INTERVENTION_ADDED = "INTERVENTION_ADDED", _("Intervention")
        AI_SUGGESTION_APPLIED = "AI_SUGGESTION_APPLIED", _("Suggestion IA appliquée")

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("auteur"),
        null=True,  # NULL means the system did it
        blank=True,
        on_delete=models.SET_NULL,  # history is kept even if the user is deleted
        related_name="ticket_events",
    )
    event_type = models.CharField(_("type"), max_length=30, choices=Type.choices)
    old_value = models.CharField(_("ancienne valeur"), max_length=255, blank=True)
    new_value = models.CharField(_("nouvelle valeur"), max_length=255, blank=True)
    created_at = models.DateTimeField(_("date"), default=timezone.now, editable=False)

    class Meta:
        verbose_name = _("événement")
        verbose_name_plural = _("historique")
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["ticket", "-created_at"], name="event_ticket_created_idx")]

    def __str__(self) -> str:
        return f"#{self.ticket_id} {self.get_event_type_display()}"


class Intervention(models.Model):
    """Work done by a technician on a ticket. A ticket can need several."""

    class Status(models.TextChoices):
        PLANNED = "PLANNED", _("Planifiée")
        IN_PROGRESS = "IN_PROGRESS", _("En cours")
        DONE = "DONE", _("Terminée")

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="interventions")
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("technicien"),
        on_delete=models.PROTECT,
        related_name="interventions",
    )
    description = models.TextField(_("travail réalisé"))
    status = models.CharField(
        _("statut"), max_length=20, choices=Status.choices, default=Status.PLANNED
    )
    started_at = models.DateTimeField(_("début"), null=True, blank=True)
    ended_at = models.DateTimeField(_("fin"), null=True, blank=True)
    created_at = models.DateTimeField(_("créée le"), default=timezone.now, editable=False)
    updated_at = models.DateTimeField(_("modifiée le"), auto_now=True)

    class Meta:
        verbose_name = _("intervention")
        verbose_name_plural = _("interventions")
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(ended_at__isnull=True)
                | Q(started_at__isnull=False, ended_at__gte=F("started_at")),
                name="intervention_ends_after_start",
                violation_error_message=_("La fin doit être postérieure au début."),
            ),
            models.CheckConstraint(
                condition=~Q(status="DONE") | Q(ended_at__isnull=False),
                name="intervention_done_has_end",
                violation_error_message=_("Une intervention terminée doit avoir une date de fin."),
            ),
        ]

    def __str__(self) -> str:
        return f"Intervention #{self.pk} sur #{self.ticket_id}"

    @property
    def duration(self):
        if self.started_at and self.ended_at:
            return self.ended_at - self.started_at
        return None
