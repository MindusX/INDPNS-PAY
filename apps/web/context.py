from django.conf import settings

from apps.merchants.oauth import configured

# Plateformes de l'écosystème INDPNS (déjà en ligne) : affichées dans le pied de page public
# et dans le menu « Plateformes » de l'espace connecté. Modifiez ici pour changer partout.
ECOSYSTEM = [
    {"name": "INDPNS", "abbr": "IN", "host": "indpns.com", "url": "https://indpns.com"},
    {"name": "INDPNS Market", "abbr": "IM", "host": "market.indpns.com", "url": "https://market.indpns.com"},
    {"name": "INDPNS Cloud", "abbr": "IC", "host": "cloud.indpns.com", "url": "https://cloud.indpns.com"},
    {"name": "Mindus Forge", "abbr": "MF", "host": "forge.indpns.com", "url": "https://forge.indpns.com"},
]


def site(request):
    return {"SITE_URL": settings.SITE_URL, "LIVE_MODE_ENABLED": settings.LIVE_MODE_ENABLED,
            "ENABLED_COUNTRIES": settings.ENABLED_COUNTRIES, "SUPPORTED_CURRENCIES": settings.SUPPORTED_CURRENCIES,
            "SOCIAL_PROVIDERS": configured(), "GOOGLE_ENABLED": any(k == "google" for k, _ in configured()),
            "ECOSYSTEM": ECOSYSTEM}
