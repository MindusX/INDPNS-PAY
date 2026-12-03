from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import oauth, views
from .forms import LoginForm

urlpatterns = [
    path("signup/", views.signup, name="signup"),
    path("login/", auth_views.LoginView.as_view(template_name="registration/login.html", authentication_form=LoginForm), name="login"),
    path("auth/<str:name>/", oauth.start, name="oauth_start"),
    path("auth/<str:name>/callback/", oauth.callback, name="oauth_callback"),
    path("onboarding/", views.onboarding, name="onboarding"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("dashboard/settings/", views.account_settings, name="settings"),
    path("dashboard/settings/password/", auth_views.PasswordChangeView.as_view(
        template_name="registration/password_change.html", success_url=reverse_lazy("settings")), name="password_change"),
    path("dashboard/audit/", views.audit_log, name="audit"),
    path("dashboard/developers/", views.developers, name="developers"),
    path("dashboard/developers/keys/new/", views.key_create, name="key_create"),
    path("dashboard/developers/keys/<int:pk>/revoke/", views.key_revoke, name="key_revoke"),
    path("dashboard/developers/webhook/", views.webhook_save, name="webhook_save"),
]
