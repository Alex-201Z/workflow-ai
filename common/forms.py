from django import forms


class StyledFormMixin:
    """Adds the Tailwind classes to every widget, so templates stay simple."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxSelectMultiple | forms.CheckboxInput):
                continue
            widget.attrs.setdefault("class", "form-input")
