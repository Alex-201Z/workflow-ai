from django import forms
from django.utils.translation import gettext_lazy as _

from common.forms import StyledFormMixin
from tickets.models import Category, Ticket


class ClassificationReviewForm(StyledFormMixin, forms.Form):
    """Pre-filled with the AI proposal; the technician may change either value."""

    category = forms.ModelChoiceField(
        label=_("Catégorie"), queryset=Category.objects.filter(is_active=True)
    )
    priority = forms.TypedChoiceField(
        label=_("Priorité"), coerce=int, choices=Ticket.Priority.choices
    )

    @classmethod
    def for_suggestion(cls, suggestion):
        payload = suggestion.payload
        return cls(
            prefix=f"s{suggestion.pk}",
            initial={
                "category": Category.objects.filter(name=payload.get("category")).first(),
                "priority": Ticket.Priority[payload["priority"]].value,
            },
        )
