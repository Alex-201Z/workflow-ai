from django.contrib.auth import views as auth_views
from django.urls import path

urlpatterns = [
    # LoginView is already marked login_not_required by Django.
    path("login/", auth_views.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    # Logout only accepts POST (a link could be triggered by a malicious page).
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
]
