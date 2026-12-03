"""Connexion sociale OAuth 2.0 (Google, GitHub) sans dépendance externe.
Un bouton n'apparaît que si CLIENT_ID et CLIENT_SECRET du fournisseur sont définis.
Seuls les e-mails VÉRIFIÉS par le fournisseur sont acceptés."""
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.shortcuts import redirect
from django.utils.crypto import constant_time_compare

from .models import audit


class OAuthError(Exception):
    pass


PROVIDERS = {
    "google": {
        "label": "Google",
        "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
        "token": "https://oauth2.googleapis.com/token",
        "scope": "openid email profile",
        "extra": {"prompt": "select_account"},
    },
    "github": {
        "label": "GitHub",
        "authorize": "https://github.com/login/oauth/authorize",
        "token": "https://github.com/login/oauth/access_token",
        "scope": "read:user user:email",
        "extra": {},
    },
}


def _creds(name):
    p = name.upper()
    return getattr(settings, f"{p}_CLIENT_ID", ""), getattr(settings, f"{p}_CLIENT_SECRET", "")


def configured():
    """[(clé, libellé)] des fournisseurs actifs."""
    return [(k, v["label"]) for k, v in PROVIDERS.items() if all(_creds(k))]


def redirect_uri(name):
    return f"{settings.SITE_URL}/auth/{name}/callback/"


def _http(url, data=None, headers=None):
    h = {"Accept": "application/json", "User-Agent": "INDPNS-Pay-OAuth/1.0"}
    h.update(headers or {})
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=h, method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read().decode())
    except (urllib.error.URLError, ValueError, TimeoutError) as e:
        raise OAuthError(f"Échec de communication avec le fournisseur : {e}")


def _profile(name, access_token):
    auth = {"Authorization": f"Bearer {access_token}"}
    if name == "google":
        u = _http("https://openidconnect.googleapis.com/v1/userinfo", headers=auth)
        if not u.get("email") or not u.get("email_verified"):
            raise OAuthError("Votre adresse Google n'est pas vérifiée.")
        return u["email"].lower(), u.get("name", "")
    if name == "github":
        u = _http("https://api.github.com/user", headers=auth)
        emails = _http("https://api.github.com/user/emails", headers=auth)
        good = [e for e in emails if isinstance(e, dict) and e.get("verified")]
        primary = next((e for e in good if e.get("primary")), good[0] if good else None)
        if not primary:
            raise OAuthError("Aucune adresse e-mail GitHub vérifiée.")
        return primary["email"].lower(), u.get("name") or u.get("login", "")
    raise OAuthError("Fournisseur inconnu.")


def start(request, name):
    if name not in dict(configured()):
        messages.error(request, "Ce mode de connexion n'est pas disponible.")
        return redirect("login")
    state = secrets.token_urlsafe(24)
    request.session["oauth_state"] = f"{name}:{state}"
    cid, _ = _creds(name)
    cfg = PROVIDERS[name]
    params = {"client_id": cid, "redirect_uri": redirect_uri(name), "response_type": "code",
              "scope": cfg["scope"], "state": state, **cfg["extra"]}
    return redirect(cfg["authorize"] + "?" + urllib.parse.urlencode(params))


def callback(request, name):
    expected = request.session.pop("oauth_state", "")
    got = f"{name}:{request.GET.get('state', '')}"
    if name not in dict(configured()) or not expected or not constant_time_compare(expected, got):
        messages.error(request, "Session de connexion invalide ou expirée. Réessayez.")
        return redirect("login")
    if request.GET.get("error") or not request.GET.get("code"):
        messages.error(request, "Connexion annulée.")
        return redirect("login")
    cid, secret = _creds(name)
    try:
        tok = _http(PROVIDERS[name]["token"], data={
            "client_id": cid, "client_secret": secret, "code": request.GET["code"],
            "redirect_uri": redirect_uri(name), "grant_type": "authorization_code"})
        if not tok.get("access_token"):
            raise OAuthError("Jeton d'accès absent.")
        email, full_name = _profile(name, tok["access_token"])
    except OAuthError as e:
        messages.error(request, str(e))
        return redirect("login")
    User = get_user_model()
    user = User.objects.filter(username=email).first()
    if user is None:
        user = User(username=email, email=email)
        user.set_unusable_password()
        user.save()
    if not user.is_active:
        messages.error(request, "Ce compte est désactivé.")
        return redirect("login")
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session["oauth_name"] = full_name[:200]
    audit(request, f"login.{name}", email)
    return redirect("dashboard")
