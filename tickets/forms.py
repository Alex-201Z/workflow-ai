from django import forms
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from accounts.models import User
from common.forms import StyledFormMixin
from customers.models import Customer

from .models import Category, Comment, Intervention, Ticket


def technicians():
    return User.objects.filter(role=User.Role.TECHNICIAN, is_active=True).order_by("first_name")


class ClientTicketForm(StyledFormMixin, forms.ModelForm):
    """What a client fills in: no customer, priority or category field.

    The customer comes from the logged-in user; the classification is the
    support team's job (helped by the AI).
    """

    class Meta:
        model = Ticket
        fields = ["title", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 6})}
        help_texts = {
            "description": _("Décrivez le problème, depuis quand, qui est concerné."),
        }


class StaffTicketCreateForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Ticket
        fields = ["customer", "title", "description", "category", "priority", "tags"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "tags": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.filter(is_active=True)
        self.fields["category"].help_text = _("Laisser vide pour demander une proposition à l'IA.")


class TicketUpdateForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Ticket
        fields = ["title", "description", "category", "priority", "assigned_to", "tags"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "tags": forms.CheckboxSelectMultiple,
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only technicians can be assigned. A CHECK constraint cannot express
        # this rule (it would need to read the user table), so the form does.
        self.fields["assigned_to"].queryset = technicians()
        self.fields["category"].queryset = Category.objects.filter(is_active=True)


class CommentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Comment
        fields = ["body", "is_internal"]
        widgets = {
            "body": forms.Textarea(
                attrs={
                    "rows": 3,
                    "aria-label": _("Votre message"),
                    "placeholder": _("Votre message…"),
                }
            )
        }
        labels = {"body": _("Votre message")}

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        if user.is_client:
            del self.fields["is_internal"]  # the service also forces it to False


class DateTimeLocalInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%dT%H:%M", **kwargs)


class InterventionForm(StyledFormMixin, forms.ModelForm):
    """ModelForm validation also runs the model's CHECK constraints in Python
    (Model.validate_constraints), so 'end before start' is reported in the
    form instead of failing in PostgreSQL."""

    class Meta:
        model = Intervention
        fields = ["technician", "description", "status", "started_at", "ended_at"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 2}),
            "started_at": DateTimeLocalInput(),
            "ended_at": DateTimeLocalInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["technician"].queryset = technicians()


class TicketFilterForm(forms.Form):
    q = forms.CharField(required=False, label=_("Recherche"))
    status = forms.ChoiceField(
        required=False, label=_("Statut"), choices=[("", _("Tous les statuts"))]
    )
    priority = forms.TypedChoiceField(
        required=False,
        coerce=int,
        empty_value=None,
        label=_("Priorité"),
        choices=[("", _("Toutes priorités")), *Ticket.Priority.choices],
    )
    category = forms.ModelChoiceField(
        required=False,
        label=_("Catégorie"),
        queryset=Category.objects.all(),
        empty_label=_("Toutes catégories"),
    )
    assigned_to = forms.ModelChoiceField(
        required=False,
        label=_("Technicien"),
        queryset=User.objects.none(),
        empty_label=_("Tous les techniciens"),
    )
    customer = forms.ModelChoiceField(
        required=False,
        label=_("Client"),
        queryset=Customer.objects.all(),
        empty_label=_("Tous les clients"),
    )

    OPEN = "OPEN"

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [
            ("", _("Tous les statuts")),
            (self.OPEN, _("Ouverts (nouveau, en attente, en cours)")),
            *Ticket.Status.choices,
        ]
        self.fields["assigned_to"].queryset = technicians()
        if user.is_client:
            # A client filters only their own tickets: no customer/technician filter.
            del self.fields["assigned_to"]
            del self.fields["customer"]
        # The filter bar shows no visible <label>: aria-label gives each
        # control its name for screen readers (audit UX3).
        for field in self.fields.values():
            field.widget.attrs.update({"class": "form-input", "aria-label": field.label})
        self.fields["q"].widget.attrs["placeholder"] = _("Rechercher…")

    def filter(self, queryset):
        if not self.is_valid():
            return queryset
        data = self.cleaned_data
        if data["q"]:
            # Q objects build "title ILIKE %x% OR description ILIKE %x%";
            # the ORM escapes the value, so no SQL injection is possible.
            queryset = queryset.filter(
                Q(title__icontains=data["q"]) | Q(description__icontains=data["q"])
            )
        if data["status"] == self.OPEN:
            queryset = queryset.open()
        elif data["status"]:
            queryset = queryset.filter(status=data["status"])
        if data["priority"]:
            queryset = queryset.filter(priority=data["priority"])
        if data["category"]:
            queryset = queryset.filter(category=data["category"])
        if data.get("assigned_to"):
            queryset = queryset.filter(assigned_to=data["assigned_to"])
        if data.get("customer"):
            queryset = queryset.filter(customer=data["customer"])
        return queryset
