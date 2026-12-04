from django.urls import path

from . import views

app_name = "ai"

urlpatterns = [
    path("tickets/<int:pk>/panel/", views.panel, name="panel"),
    path("tickets/<int:pk>/classify/", views.classify, name="classify"),
    path("tickets/<int:pk>/summarize/", views.summarize, name="summarize"),
    path("suggestions/<int:pk>/review/", views.review, name="review"),
]
