"""INDPNS Pay — configuration. Tout se règle par variables d'environnement (ou fichier .env)."""
import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Mini-chargeur .env (sans dépendance)
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    for _line in _env_file.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))


def env(key, default=""):
    return os.environ.get(key, default)


DEBUG = env("DEBUG", "0") == "1"
SECRET_KEY = env("SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise ImproperlyConfigured("SECRET_KEY est obligatoire (ou lancez avec DEBUG=1 en local).")

SITE_URL = env("SITE_URL", "http://localhost:8000" if DEBUG else "https://play.indns.com").rstrip("/")
ALLOWED_HOSTS = [h.strip() for h in env("ALLOWED_HOSTS", "play.indns.com,localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("CSRF_TRUSTED_ORIGINS", "https://play.indns.com").split(",") if o.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.ledger",
    "apps.merchants",
    "apps.payments",
    "apps.web",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.merchants.middleware.RequireMerchantMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "apps.web.context.site",
    ]},
}]

if env("DATABASE_URL"):  # ex. Neon : postgresql://user:pass@ep-xxx.neon.tech/dbname?sslmode=require
    from urllib.parse import parse_qs, unquote, urlparse
    _u = urlparse(env("DATABASE_URL"))
    _q = {k: v[0] for k, v in parse_qs(_u.query).items()}
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": _u.path.lstrip("/"), "USER": unquote(_u.username or ""), "PASSWORD": unquote(_u.password or ""),
        "HOST": _u.hostname, "PORT": str(_u.port or 5432),
        "CONN_MAX_AGE": 0,  # Neon ferme les connexions inactives : pas de connexions persistantes
        "OPTIONS": {"sslmode": _q.get("sslmode", "require")},
    }}
elif env("DB_NAME"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME"), "USER": env("DB_USER", "postgres"),
        "PASSWORD": env("DB_PASSWORD"), "HOST": env("DB_HOST", "localhost"),
        "PORT": env("DB_PORT", "5432"),
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fr"
TIME_ZONE = "America/Port-au-Prince"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/dashboard/"
LOGOUT_REDIRECT_URL = "/"

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env("SECURE_SSL_REDIRECT", "0") == "1"  # laissez le proxy (Caddy/nginx) gérer HTTPS
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_AGE = 60 * 60 * 8
X_FRAME_OPTIONS = "DENY"

# ---------- Paramètres métier INDPNS Pay ----------
# Géoblocage : pays où l'inscription marchand est autorisée (à valider avec l'avis juridique).
ENABLED_COUNTRIES = [c.strip().upper() for c in env("ENABLED_COUNTRIES", "DO,HT").split(",") if c.strip()]
SUPPORTED_CURRENCIES = [c.strip().upper() for c in env("SUPPORTED_CURRENCIES", "USD,DOP,HTG,EUR").split(",") if c.strip()]
# Mode live : DÉSACTIVÉ tant qu'un PSP agréé, un contrat et un avis juridique ne sont pas en place.
LIVE_MODE_ENABLED = env("LIVE_MODE_ENABLED", "0") == "1"
DEFAULT_PROVIDER = env("DEFAULT_PROVIDER", "sandbox")
PROVIDER_WEBHOOK_SECRET = env("PROVIDER_WEBHOOK_SECRET") or SECRET_KEY
# Frais plateforme (hypothèse illustrative du plan : 0,30 %). Points de base + fixe en unités mineures.
PLATFORM_FEE_BPS = int(env("PLATFORM_FEE_BPS", "30"))
PLATFORM_FEE_FIXED = int(env("PLATFORM_FEE_FIXED", "0"))
WEBHOOK_MAX_ATTEMPTS = int(env("WEBHOOK_MAX_ATTEMPTS", "8"))
API_RATE_LIMIT_PER_MIN = int(env("API_RATE_LIMIT_PER_MIN", "120"))
MAX_AMOUNT_MINOR = 99_999_999
# Connexion sociale (OAuth 2.0). URI de redirection à déclarer : {SITE_URL}/auth/google/callback/ et /auth/github/callback/
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = env("GOOGLE_CLIENT_SECRET")
GITHUB_CLIENT_ID = env("GITHUB_CLIENT_ID")
GITHUB_CLIENT_SECRET = env("GITHUB_CLIENT_SECRET")
