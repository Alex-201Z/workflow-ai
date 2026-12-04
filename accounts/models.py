from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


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

    role = models.CharField(
        _("rôle"),
        max_length=20,
        choices=Role.choices,
        default=Role.CLIENT,
        db_index=True,
    )

    class Meta:
        verbose_name = _("utilisateur")
        verbose_name_plural = _("utilisateurs")

    def __str__(self) -> str:
        return self.get_full_name() or self.username

    @property
    def is_staff_member(self) -> bool:
        """True for anyone working for the support company (not a client)."""
        return self.role in {self.Role.ADMIN, self.Role.MANAGER, self.Role.TECHNICIAN}
