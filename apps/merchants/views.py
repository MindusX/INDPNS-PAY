import ipaddress
import socket
from urllib.parse import urlparse

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import OnboardingForm, ProfileForm, SignupForm
from .models import ApiKey, Merchant, audit


def signup(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            user = get_user_model().objects.create_user(username=d["email"], email=d["email"], password=d["password"])
            merchant = Merchant.objects.create(user=user, business_name=d["business_name"], country=d["country"])
            merchant.rotate_webhook_secret()
            _, raw = ApiKey.issue(merchant, "test")
        login(request, user)
        request.session["new_key"] = raw  # affichée une seule fois
        audit(request, "merchant.signup", d["business_name"], merchant)
        return redirect("developers")
    return render(request, "registration/signup.html", {"form": form})


def validate_webhook_url(url):
    """Anti-SSRF : https obligatoire (hors DEBUG) et adresses privées interdites."""
    p = urlparse(url)
    if p.scheme not in ("https", "http") or not p.hostname:
        return "URL invalide."
    if p.scheme == "http" and not settings.DEBUG:
        return "L'URL doit utiliser HTTPS."
    if settings.DEBUG:
        return None
    try:
        for info in socket.getaddrinfo(p.hostname, p.port or 443):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return "Les adresses privées ou locales ne sont pas autorisées."
    except socket.gaierror:
        return "Nom d'hôte introuvable."
    return None


@login_required
def developers(request):
    merchant = request.user.merchant
    new_key = request.session.pop("new_key", None)
    new_secret = request.session.pop("new_secret", None)
    return render(request, "dashboard/developers.html", {
        "merchant": merchant,
        "keys": merchant.keys.filter(revoked_at__isnull=True),
        "new_key": new_key,
        "new_secret": new_secret,
        "page": "developers",
    })


@login_required
@require_POST
def key_create(request):
    _, raw = ApiKey.issue(request.user.merchant, "test")
    request.session["new_key"] = raw
    audit(request, "apikey.create")
    return redirect("developers")


@login_required
@require_POST
def key_revoke(request, pk):
    key = request.user.merchant.keys.filter(pk=pk, revoked_at__isnull=True).first()
    if key:
        key.revoked_at = timezone.now()
        key.save(update_fields=["revoked_at"])
        audit(request, "apikey.revoke", str(key))
        messages.success(request, "Clé révoquée.")
    return redirect("developers")


@login_required
@require_POST
def webhook_save(request):
    merchant = request.user.merchant
    url = request.POST.get("url", "").strip()
    if url:
        error = validate_webhook_url(url)
        if error:
            messages.error(request, error)
            return redirect("developers")
    merchant.webhook_url = url
    merchant.save(update_fields=["webhook_url"])
    if request.POST.get("rotate") or not merchant.webhook_secret:
        request.session["new_secret"] = merchant.rotate_webhook_secret()
    audit(request, "webhook.update", url)
    messages.success(request, "Endpoint de webhook enregistré.")
    return redirect("developers")


@login_required
def account_settings(request):
    merchant = request.user.merchant
    form = ProfileForm(request.POST or None, instance=merchant)
    if request.method == "POST" and form.is_valid():
        form.save()
        audit(request, "merchant.profile.update", merchant.business_name)
        messages.success(request, "Profil mis à jour.")
        return redirect("settings")
    return render(request, "dashboard/settings.html", {"page": "settings", "merchant": merchant, "form": form})


@login_required
def audit_log(request):
    from .models import AuditLog
    entries = AuditLog.objects.filter(merchant=request.user.merchant)[:200]
    return render(request, "dashboard/audit.html", {"page": "audit", "entries": entries})


@login_required
def onboarding(request):
    """Étape obligatoire après une connexion sociale : pays (géoblocage) et nom de l'entreprise."""
    if hasattr(request.user, "merchant"):
        return redirect("dashboard")
    initial = {"business_name": request.session.get("oauth_name", "")}
    form = OnboardingForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            merchant = Merchant.objects.create(user=request.user, business_name=d["business_name"], country=d["country"])
            merchant.rotate_webhook_secret()
            _, raw = ApiKey.issue(merchant, "test")
        request.session["new_key"] = raw
        audit(request, "merchant.signup.social", d["business_name"], merchant)
        return redirect("developers")
    return render(request, "registration/onboarding.html", {"form": form})
