from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import LoginForm

urlpatterns = [
    path("signup/", views.signup, name="signup"),
    path("login/", auth_views.LoginView.as_view(template_name="registration/login.html", authentication_form=LoginForm), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("dashboard/developers/", views.developers, name="developers"),
    path("dashboard/developers/keys/new/", views.key_create, name="key_create"),
    path("dashboard/developers/keys/<int:pk>/revoke/", views.key_revoke, name="key_revoke"),
    path("dashboard/developers/webhook/", views.webhook_save, name="webhook_save"),
]
