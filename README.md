# INDPNS Pay — plateforme de paiement (Django)

Implémentation du « Plan fondateur complet » (v1.0, 2 décembre 2026) : **couche logicielle** (Gateway, Business Dashboard, Connect API, ledger, rapprochement) branchée sur un PSP via un adaptateur. Le PSP fourni est un **sandbox** : aucun argent réel n'est déplacé. Le mode live est verrouillé tant qu'un partenaire agréé, un contrat et un avis juridique ne sont pas en place (cf. plan, sections 7 et 8).

## Démarrage local (2 minutes)
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export DEBUG=1
python manage.py makemigrations ledger merchants payments web
python manage.py migrate
python manage.py createsuperuser        # console interne /admin/
python manage.py runserver
```
Puis : http://localhost:8000 → créer un compte → *Développeurs* (clé `sk_test_…`) → *Paiements > Nouveau lien*.
Tests : `python manage.py test`

## Mise en ligne sur play.indns.com (Docker + HTTPS automatique)
1. DNS : enregistrement A `play.indns.com` → IP du serveur (ports 80/443 ouverts).
2. `cp .env.example .env` puis renseigner `SECRET_KEY`, `DB_PASSWORD`, `PROVIDER_WEBHOOK_SECRET` (valeurs longues et aléatoires).
3. `docker compose up -d --build` — Caddy obtient le certificat HTTPS ; le `worker` livre les webhooks avec retries.
4. `docker compose exec web python manage.py createsuperuser`
5. Sauvegardez le dossier `apps/*/migrations` généré au premier démarrage (versionnez-le avec le code).

Sans Docker : `gunicorn config.wsgi` derrière nginx/Caddy, `python manage.py collectstatic`, et `python manage.py deliver_webhooks --loop` en service systemd.

## Nouveautés de la version 2
- **Responsive corrigé** : grilles `minmax(min(…,100%),1fr)`, tableaux dans des conteneurs défilants, blocs de code/URL/clés qui se replient, navigation qui passe à la ligne, tableau de bord à une colonne sur mobile, checkout adapté.
- **Site public** : accueil complet (étapes, produits, cas d'usage, FAQ, appel à l'action), documentation avec sommaire et exemples cURL/Python/Node/PHP, contact (anti-spam), conditions et confidentialité (projets à faire valider), 404/500, `robots.txt`, `sitemap.txt`, `/healthz`.
- **Tableau de bord** : graphique 14 jours, recherche/filtres/pagination des paiements, export CSV, annulation, remboursements, clients, détail d'événement, paramètres du compte, changement de mot de passe, journal d'audit.
- **API** : `POST /v1/payment-intents/{id}/cancel`.
- Si vous aviez déjà généré des migrations, relancez `makemigrations` (nouveaux champs `website`, `support_email`, modèle `ContactMessage`).

## Nouveautés de la version 3
- **Connexion et inscription via Google et GitHub** (OAuth 2.0 sans dépendance, état anti-CSRF, e-mail vérifié obligatoire, onboarding entreprise/pays pour les nouveaux comptes). Renseignez `GOOGLE_CLIENT_ID/SECRET` et/ou `GITHUB_CLIENT_ID/SECRET` dans `.env` ; les boutons n'apparaissent que si le fournisseur est configuré. URI de redirection : `https://play.indns.com/auth/google/callback/` et `/auth/github/callback/`.
- **Documentation multi-pages (23 sections)** sur `/docs/` : concepts, API, idempotence, webhooks et signatures (Python, Node, PHP, Go), erreurs, tests, mise en production, rapprochement, ledger, adaptateurs, sécurité, auto-hébergement, connexion sociale, journal des modifications.
- **Nouvelles pages publiques** : produits (9 fiches), à propos, conformité, feuille de route, FAQ, glossaire ; accueil, tarifs, sécurité et disponibilité enrichis ; pied de page complet ; `sitemap.txt` mis à jour.
- **Tableau de bord** : checklist « Premiers pas ».
- Aucun nouveau modèle : pas de nouvelle migration par rapport à la v2.

## Fonctionnalités
- Site public : accueil, tarifs, disponibilité par pays, sécurité, statut, documentation développeur.
- Marchands : inscription (géoblocage `ENABLED_COUNTRIES`), vérification KYB manuelle via l'admin (`status`), clés API hachées, webhooks, audit log.
- Paiements : liens/checkout hébergé, API `/v1/payment-intents`, `/v1/refunds`, `/v1/balance-transactions`, `/v1/webhook-endpoints`, `Idempotency-Key` obligatoire, montants en entiers, limitation de débit.
- Webhooks entrants du PSP (`/webhooks/provider/<psp>/`) : signature, anti-rejeu, idempotence. Webhooks sortants signés (HMAC-SHA256), outbox, retries exponentiels, dead-letter, rejeu.
- Ledger en double entrée immuable, rapprochement : `python manage.py reconcile [--psp-report releve.csv]`.
- Architecture « provider-agnostic » : ajouter un PSP = une classe dans `apps/payments/providers/` + l'enregistrer dans `REGISTRY`.

## Ce qui reste à faire avant le live (hors code)
Entité contractante, avis juridique RD/Haïti, contrat PSP et adaptateur réel, MFA/passkeys, i18n EN/ES, pentest, sauvegardes testées, CGU/confidentialité, support, audit PCI (SAQ A via checkout hébergé).

## Utiliser Neon (ou tout PostgreSQL géré)
Dans `.env` : `DATABASE_URL=postgresql://user:motdepasse@ep-xxxx.neon.tech/neondb?sslmode=require` (laissez `DB_*` vides).
Avec Neon, supprimez le service `db` (et `depends_on: [db]`) de `docker-compose.yml`. Utilisez l'URL de connexion directe pour les migrations.
