from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class Customer(models.Model):
    """A client organisation that opens support requests.

    Not to be confused with a user: several users with the CLIENT role can
    belong to one customer (see accounts.User.customer).
    """

    name = models.CharField(_("nom"), max_length=200)
    contact_email = models.EmailField(_("e-mail de contact"), unique=True)
    phone = models.CharField(_("téléphone"), max_length=30, blank=True)
    address = models.TextField(_("adresse"), blank=True)
    notes = models.TextField(_("notes internes"), blank=True)
    created_at = models.DateTimeField(_("créé le"), default=timezone.now, editable=False)
    updated_at = models.DateTimeField(_("modifié le"), auto_now=True)

    class Meta:
        verbose_name = _("client")
        verbose_name_plural = _("clients")
        ordering = ["name"]
        indexes = [models.Index(fields=["name"], name="customer_name_idx")]

    def __str__(self) -> str:
        return self.name
