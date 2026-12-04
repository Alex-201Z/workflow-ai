from django.urls import path

from . import views

app_name = "tickets"

urlpatterns = [
    path("", views.TicketListView.as_view(), name="list"),
    path("new/", views.TicketCreateView.as_view(), name="create"),
    path("<int:pk>/", views.TicketDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", views.TicketUpdateView.as_view(), name="update"),
    path("<int:pk>/delete/", views.TicketDeleteView.as_view(), name="delete"),
    # Workflow actions (POST only)
    path("<int:pk>/status/", views.change_status, name="change_status"),
    path("<int:pk>/take/", views.take_ticket, name="take"),
    path("<int:pk>/comments/", views.add_comment, name="add_comment"),
    path("<int:pk>/interventions/", views.add_intervention, name="add_intervention"),
    path(
        "interventions/<int:pk>/complete/",
        views.complete_intervention,
        name="complete_intervention",
    ),
]
