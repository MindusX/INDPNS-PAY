from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.db import connection
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render

from apps.payments.models import Payment, WebhookEvent

from .forms import ContactForm


def home(request):
    return render(request, "web/home.html", {"sandbox_count": Payment.objects.filter(status="succeeded").count()})


def pricing(request):
    return render(request, "web/pricing.html", {"fee_percent": settings.PLATFORM_FEE_BPS / 100})


def availability(request):
    return render(request, "web/availability.html")


def security(request):
    return render(request, "web/security.html")


def status(request):
    pending = WebhookEvent.objects.filter(status="pending").count()
    return render(request, "web/status.html", {"pending": pending})


DOCS_NAV = [
    ("Démarrer", [("introduction", "Introduction"), ("quickstart", "Démarrage rapide"), ("concepts", "Concepts et états")]),
    ("API", [("authentication", "Authentification"), ("idempotency", "Idempotence"), ("payment-intents", "Paiements"),
             ("checkout", "Checkout hébergé"), ("refunds", "Remboursements"), ("balance-transactions", "Mouvements comptables"),
             ("errors", "Erreurs"), ("rate-limits", "Limites de débit"), ("api-reference", "Référence de l'API")]),
    ("Webhooks", [("webhooks", "Webhooks"), ("webhook-signatures", "Vérifier les signatures")]),
    ("Sandbox et production", [("testing", "Tests"), ("go-live", "Passer en production"), ("reconciliation", "Rapprochement")]),
    ("Architecture", [("ledger", "Ledger"), ("providers", "Adaptateurs de prestataires"), ("security-practices", "Sécurité")]),
    ("Auto-hébergement", [("self-hosting", "Déploiement"), ("social-login", "Connexion Google / GitHub")]),
    ("Référence", [("changelog", "Journal des modifications")]),
]
_DOCS_FLAT = [(slug, title, group) for group, items in DOCS_NAV for slug, title in items]


def docs(request):
    return docs_page(request, "introduction")


def docs_page(request, slug):
    flat = [x[0] for x in _DOCS_FLAT]
    if slug not in flat:
        raise Http404
    i = flat.index(slug)
    return render(request, f"docs/{slug}.html", {
        "docs_nav": DOCS_NAV, "slug": slug, "doc_title": _DOCS_FLAT[i][1], "doc_group": _DOCS_FLAT[i][2],
        "prev": _DOCS_FLAT[i - 1][:2] if i > 0 else None,
        "next": _DOCS_FLAT[i + 1][:2] if i < len(flat) - 1 else None})


PRODUCTS = {
    "payments": {"title": "Paiements", "status": "Disponible (sandbox)", "tagline": "Acceptez, suivez et remboursez des paiements via un partenaire agréé.",
        "intro": "Créez un paiement par API ou par lien, laissez le client payer sur une page hébergée et recevez une confirmation authentifiée.",
        "features": [("Liens de paiement", "Créés en un clic depuis le tableau de bord ou par API."), ("Statuts explicites", "requires_payment_method, processing, succeeded, failed, canceled."),
                     ("Remboursements", "Totaux ou partiels, avec garde-fou sur le montant remboursable."), ("Annulation", "Annulez un paiement non réglé avant son expiration."),
                     ("Multi-devises", "USD, DOP, HTG et EUR selon ce que le partenaire traite réellement."), ("Export", "CSV des paiements filtrés, protégé contre l'injection de formules.")],
        "points": ["Aucune donnée de carte complète chez INDPNS.", "Un paiement asynchrone n'est jamais payé avant confirmation authentifiée.", "Promesses limitées aux pays et devises réellement supportés."], "doc": "payment-intents"},
    "checkout": {"title": "Checkout hébergé", "status": "Disponible (sandbox)", "tagline": "Une page de paiement rapide, mobile-first et accessible.",
        "intro": "Redirigez vos clients vers une page de paiement prête à l'emploi : aucun formulaire de carte à construire ni à sécuriser.",
        "features": [("Mobile-first", "Disposition adaptée aux petits écrans."), ("Accessible", "Libellés, focus visible et contrastes visés WCAG 2.2 AA."), ("Nouvelle tentative", "Le client peut réessayer après un refus sur le même lien."), ("Retour marchand", "Lien de retour via success_url après réussite.")],
        "points": ["Seuls les 4 derniers chiffres de carte sont conservés.", "Secret propre à chaque lien de paiement."], "doc": "checkout"},
    "api": {"title": "API et sandbox", "status": "Disponible", "tagline": "Une API REST cohérente, idempotente et documentée.",
        "intro": "Intégrez en quelques lignes, testez avec des cartes de test et suivez chaque requête grâce à un identifiant de corrélation.",
        "features": [("Idempotence", "Idempotency-Key obligatoire sur les créations."), ("Clés hachées", "Stockées sous forme de hash SHA-256, révocables."), ("Limitation de débit", "120 requêtes/minute par clé par défaut."), ("Erreurs claires", "Format unique avec type, code et message.")],
        "points": ["Montants en entiers (unités mineures).", "Versionnement explicite /v1."], "doc": "api-reference"},
    "webhooks": {"title": "Webhooks", "status": "Disponible", "tagline": "Des événements signés, livrés avec retries et rejouables.",
        "intro": "Soyez notifié de chaque changement d'état par une requête HTTPS signée HMAC-SHA256.",
        "features": [("Signature et horodatage", "Rejetez tout événement falsifié ou rejoué."), ("Retries exponentiels", "8 tentatives puis mise en dead-letter."), ("Rejeu manuel", "Depuis le journal des événements."), ("Protection SSRF", "Les adresses privées sont refusées.")],
        "points": ["Dédupliquez par identifiant d'événement.", "Répondez 2xx rapidement, traitez ensuite."], "doc": "webhooks"},
    "ledger": {"title": "Ledger et rapprochement", "status": "Disponible", "tagline": "Un registre en double entrée, immuable et rapprochable.",
        "intro": "Chaque mouvement est enregistré en partie double. Les corrections se font par contre-écriture, jamais par modification.",
        "features": [("Double entrée", "Débits = crédits, vérifié à chaque écriture."), ("Immuable", "Aucune modification ni suppression des écritures."), ("Rapprochement", "Commande reconcile et comparaison avec le relevé du partenaire."), ("Séparation", "Fonds clients, créances PSP et revenus distincts.")],
        "points": ["Le ledger n'est pas un compte bancaire.", "INDPNS ne détient pas les fonds des clients."], "doc": "ledger"},
    "risk": {"title": "Risque et conformité", "status": "Disponible (socle)", "tagline": "Géoblocage, vérification KYB et journal d'audit.",
        "intro": "Un socle de conformité pour n'ouvrir que ce qui est autorisé, avec une traçabilité complète des actions sensibles.",
        "features": [("Géoblocage", "Inscription limitée aux pays autorisés."), ("Vérification KYB", "Statuts pending, verified, suspended gérés par l'équipe."), ("Journal d'audit", "Clés, webhooks, remboursements, exports."), ("Suspension", "Un compte suspendu perd l'accès API immédiatement.")],
        "points": ["Les contrôles réglementaires lourds sont portés par le partenaire agréé.", "Screening et surveillance avancés : feuille de route."], "doc": "go-live"},
    "billing": {"title": "Facturation et abonnements", "status": "À venir (V2)", "tagline": "Abonnements, factures, essais et relances.",
        "intro": "Paiements récurrents pour les SaaS et plateformes, avec gestion des échecs et du prorata.",
        "features": [("Abonnements", "Forfaits mensuels ou annuels."), ("Relances", "Nouvelles tentatives et notifications."), ("Factures", "Documents conformes à la fiscalité locale."), ("Essais", "Périodes d'essai configurables.")],
        "points": ["Dépend de la prise en charge du récurrent par le partenaire."], "doc": "go-live"},
    "marketplaces": {"title": "Marketplaces et versements", "status": "À venir (V2)", "tagline": "Commissions, partage de paiement et versements vendeurs.",
        "intro": "Permettez à une plateforme d'encaisser pour le compte de vendeurs, via un prestataire autorisé.",
        "features": [("Commissions", "Part plateforme configurable."), ("Split payments", "Répartition entre vendeurs."), ("Versements", "Via un prestataire autorisé uniquement."), ("Litiges", "Suivi des contestations.")],
        "points": ["Le modèle marketplace doit être approuvé par le partenaire de paiement."], "doc": "go-live"},
    "cards": {"title": "Cartes et portefeuille", "status": "Après validation légale", "tagline": "Émission de cartes et comptes de paiement, sous cadre réglementaire.",
        "intro": "Hors périmètre actuel : ces services exigent un sponsor BIN, un issuer processor et des autorisations explicites.",
        "features": [("Cartes virtuelles/physiques", "Via sponsor BIN et issuer processor."), ("Portefeuille", "Uniquement sous un modèle légal autorisé."), ("Transferts", "Via opérateurs autorisés.")],
        "points": ["Aucune annonce avant accord écrit, approbation du programme et disponibilité opérationnelle."], "doc": "go-live"},
}


def products(request):
    return render(request, "web/products.html", {"products": PRODUCTS.items()})


def product(request, slug):
    p = PRODUCTS.get(slug)
    if not p:
        raise Http404
    return render(request, "web/product.html", {"p": p, "slug": slug, "products": PRODUCTS.items()})


def about(request):
    return render(request, "web/about.html")


def compliance(request):
    return render(request, "web/compliance.html")


def roadmap(request):
    return render(request, "web/roadmap.html")


def faq(request):
    return render(request, "web/faq.html")


def glossary(request):
    return render(request, "web/glossary.html")


def terms(request):
    return render(request, "web/terms.html")


def privacy(request):
    return render(request, "web/privacy.html")


def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == "POST":
        ip = request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[0].strip()
        key = f"contact:{ip}"
        cache.add(key, 0, 3600)
        if form.is_valid():
            if form.cleaned_data.get("website"):  # honeypot rempli : on fait semblant
                return redirect("contact")
            if cache.incr(key) > 5:
                messages.error(request, "Trop de messages envoyés. Réessayez plus tard.")
            else:
                form.save()
                messages.success(request, "Message envoyé. Nous vous répondrons par e-mail.")
                return redirect("contact")
    return render(request, "web/contact.html", {"form": form})


def healthz(request):
    try:
        connection.ensure_connection()
        return JsonResponse({"status": "ok"})
    except Exception:
        return JsonResponse({"status": "db_unavailable"}, status=503)


def robots(request):
    body = f"User-agent: *\nDisallow: /dashboard/\nDisallow: /admin/\nDisallow: /pay/\nSitemap: {settings.SITE_URL}/sitemap.txt\n"
    return HttpResponse(body, content_type="text/plain")


def sitemap(request):
    paths = ["", "docs/", "products/", "about/", "compliance/", "roadmap/", "faq/", "glossary/", "pricing/",
             "availability/", "security/", "status/", "contact/", "terms/", "privacy/"]
    paths += [f"docs/{x[0]}/" for x in _DOCS_FLAT] + [f"products/{k}/" for k in PRODUCTS]
    return HttpResponse("\n".join(f"{settings.SITE_URL}/{p}" for p in paths), content_type="text/plain")
