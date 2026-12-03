from django.conf import settings

from apps.merchants.oauth import configured


def site(request):
    return {"SITE_URL": settings.SITE_URL, "LIVE_MODE_ENABLED": settings.LIVE_MODE_ENABLED,
            "ENABLED_COUNTRIES": settings.ENABLED_COUNTRIES, "SUPPORTED_CURRENCIES": settings.SUPPORTED_CURRENCIES, "SOCIAL_PROVIDERS": configured(), "GOOGLE_ENABLED": any(k == "google" for k, _ in configured())}
