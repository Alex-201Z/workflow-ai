from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


class WorkflowUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # A superuser is an administrator of the application, never a client.
        extra_fields.setdefault("role", User.Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """Application user.

    A custom user model is declared before the first migration, as Django
    recommends: swapping it later would require rewriting the database.
    The role drives what the user is allowed to see and do.
    """

    class Role(models.TextChoices):
        ADMIN = "ADMIN", _("Administrateur")
        MANAGER = "MANAGER", _("Responsable")
        TECHNICIAN = "TECHNICIAN", _("Technicien")
        CLIENT = "CLIENT", _("Client")

    # Least privilege: a user created without an explicit role is a client.
    role = models.CharField(
        _("rôle"),
        max_length=20,
        choices=Role.choices,
        default=Role.CLIENT,
        db_index=True,
    )
    customer = models.ForeignKey(
        "customers.Customer",
        verbose_name=_("client"),
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="users",
        help_text=_("Obligatoire pour un utilisateur client, vide pour le personnel."),
    )

    objects = WorkflowUserManager()

    class Meta:
        verbose_name = _("utilisateur")
        verbose_name_plural = _("utilisateurs")
        constraints = [
            # Enforced by PostgreSQL itself, not only by Django forms:
            # a client belongs to a customer, a staff member belongs to none.
            models.CheckConstraint(
                condition=(
                    Q(role="CLIENT", customer__isnull=False)
                    | (~Q(role="CLIENT") & Q(customer__isnull=True))
                ),
                name="user_client_has_customer",
                violation_error_message=_(
                    "Un client doit être rattaché à une entreprise cliente, "
                    "un membre du personnel ne doit pas l'être."
                ),
            ),
        ]

    def __str__(self) -> str:
        return self.get_full_name() or self.username

    @property
    def is_staff_member(self) -> bool:
        """True for anyone working for the support company (not a client)."""
        return self.role in {self.Role.ADMIN, self.Role.MANAGER, self.Role.TECHNICIAN}

    @property
    def is_client(self) -> bool:
        return self.role == self.Role.CLIENT
