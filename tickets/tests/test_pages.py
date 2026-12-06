"""Error pages and accessibility details found by the audit."""

import pytest
from django.template.loader import render_to_string
from django.urls import reverse

from accounts.tests.factories import UserFactory
from tickets.forms import TicketFilterForm

pytestmark = pytest.mark.django_db


def test_missing_ticket_uses_the_application_404_page(client):
    # Tests run with DEBUG=False, like the demo mode: no Django debug page.
    client.force_login(UserFactory())
    response = client.get(reverse("tickets:detail", args=[999999]))

    assert response.status_code == 404
    assert "Retour à l'accueil" in response.content.decode()


def test_500_page_renders_without_any_context():
    # Django renders 500.html with no request, user or context processor.
    html = render_to_string("500.html")
    assert "Une erreur inattendue" in html


def test_filter_controls_have_an_accessible_name():
    form = TicketFilterForm(user=UserFactory())
    for name, field in form.fields.items():
        assert field.widget.attrs["aria-label"] == field.label, name
    assert form.fields["q"].widget.attrs["placeholder"]


def test_field_errors_are_linked_to_their_input(client):
    # Django points aria-describedby at "<id>_error": the element must exist.
    client.force_login(UserFactory())
    response = client.post(reverse("tickets:create"), {"title": ""})

    content = response.content.decode()
    assert 'aria-describedby="id_title_error"' in content
    assert 'id="id_title_error"' in content
