from django import forms

from common.forms import StyledFormMixin

from .models import Customer


class CustomerForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Customer
        fields = ["name", "contact_email", "phone", "address", "notes"]
        widgets = {
            "address": forms.Textarea(attrs={"rows": 2}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_contact_email(self):
        # Normalised so that "Contact@X.example" and "contact@x.example" collide
        # on the unique constraint instead of creating a duplicate customer.
        return self.cleaned_data["contact_email"].strip().lower()
