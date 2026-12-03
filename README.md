# INDPNS Pay — plateforme de paiement (Django)

Implémentation du « Plan fondateur complet » (v1.0, 2 décembre 2026) : **couche logicielle** (Gateway, Business Dashboard, Connect API, ledger, rapprochement) branchée sur un PSP via un adaptateur. Le PSP fourni est un **sandbox** : aucun argent réel n'est déplacé. Le mode live est verrouillé tant qu'un partenaire agréé, un contrat et un avis juridique ne sont pas en place (cf. plan, sections 7 et 8).

## Démarrage local (2 minutes)
```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export DEBUG=1
python manage.py makemigrations ledger merchants payments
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
