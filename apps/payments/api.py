"""API REST /v1 — authentification Bearer (clé secrète), JSON, Idempotency-Key obligatoire sur les créations."""
import json
import secrets
from functools import wraps

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from apps.ledger.models import Entry
from apps.merchants.models import ApiKey, audit
from apps.merchants.views import validate_webhook_url

from .models import Payment
from .services import (PaymentError, cancel_payment, create_payment, create_refund, serialize_payment, serialize_refund)


def _err(status, type_, message, code=None):
    return JsonResponse({"error": {"type": type_, "code": code, "message": message}}, status=status)


def api_view(methods):
    def deco(fn):
        @csrf_exempt
        @wraps(fn)
        def wrapper(request, *args, **kwargs):
            cid = "req_" + secrets.token_hex(8)

            def done(resp):
                resp["X-Correlation-Id"] = cid
                return resp

            if request.method not in methods:
                return done(_err(405, "invalid_request", "Méthode non autorisée."))
            auth = request.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                return done(_err(401, "authentication_error", "Clé API manquante (Authorization: Bearer sk_...)."))
            key = ApiKey.objects.select_related("merchant").filter(
                key_hash=ApiKey.hash(auth[7:].strip()), revoked_at__isnull=True).first()
            if not key or key.merchant.status == "suspended":
                return done(_err(401, "authentication_error", "Clé API invalide."))
            bucket = f"rl:{key.pk}:{int(__import__('time').time() // 60)}"
            cache.add(bucket, 0, 120)
            if cache.incr(bucket) > settings.API_RATE_LIMIT_PER_MIN:
                return done(_err(429, "rate_limit", "Trop de requêtes."))
            request.merchant, request.api_key, request.json = key.merchant, key, {}
            if request.method == "POST":
                try:
                    request.json = json.loads(request.body or b"{}")
                    if not isinstance(request.json, dict):
                        raise ValueError
                except ValueError:
                    return done(_err(400, "invalid_request", "Corps JSON invalide."))
            try:
                return done(fn(request, *args, **kwargs))
            except PaymentError as e:
                return done(_err(400, "invalid_request", str(e), e.code))
        return wrapper
    return deco


@api_view(["POST"])
def payment_intents_create(request):
    idem = request.headers.get("Idempotency-Key", "").strip()
    if not idem:
        return _err(400, "invalid_request", "L'en-tête Idempotency-Key est obligatoire.", "idempotency_key_required")
    j = request.json
    payment, created = create_payment(
        request.merchant, amount=j.get("amount"), currency=j.get("currency", ""), mode=request.api_key.mode,
        reference=str(j.get("reference", "")), description=str(j.get("description", "")),
        customer_email=str(j.get("customer_email", "")), idempotency_key=idem,
        success_url=str(j.get("success_url", "")), cancel_url=str(j.get("cancel_url", "")),
        metadata=j.get("metadata") if isinstance(j.get("metadata"), dict) else {})
    return JsonResponse(serialize_payment(payment), status=201 if created else 200)


@api_view(["GET"])
def payment_intent_detail(request, pk):
    p = Payment.objects.filter(pk=pk, merchant=request.merchant).first()
    if not p:
        return _err(404, "invalid_request", "Paiement introuvable.")
    return JsonResponse(serialize_payment(p))


@api_view(["GET"])
def payment_intents_list(request):
    qs = Payment.objects.filter(merchant=request.merchant, mode=request.api_key.mode)[:50]
    return JsonResponse({"object": "list", "data": [serialize_payment(p) for p in qs]})


@api_view(["POST"])
def refunds_create(request):
    idem = request.headers.get("Idempotency-Key", "").strip()
    if not idem:
        return _err(400, "invalid_request", "L'en-tête Idempotency-Key est obligatoire.", "idempotency_key_required")
    p = Payment.objects.filter(pk=request.json.get("payment_intent"), merchant=request.merchant).first()
    if not p:
        return _err(404, "invalid_request", "Paiement introuvable.")
    cache_key = f"idem:refund:{request.merchant.id}:{idem}"
    previous = cache.get(cache_key)
    if previous:
        return JsonResponse(previous, status=200)
    refund = create_refund(p, request.json.get("amount"), str(request.json.get("reason", "")))
    data = serialize_refund(refund)
    cache.set(cache_key, data, 24 * 3600)
    audit(request, "refund.api", refund.id, request.merchant)
    return JsonResponse(data, status=201)


@api_view(["GET"])
def balance_transactions(request):
    entries = (Entry.objects.filter(account__code=f"merchant:{request.merchant.id}:payable")
               .select_related("journal")[:100])
    data = [{"id": f"bt_{e.pk}", "object": "balance_transaction", "type": e.journal.source_type,
             "source": e.journal.source_id.split(":")[0], "amount": e.credit - e.debit,
             "currency": e.currency.lower(), "created": int(e.created_at.timestamp())} for e in entries]
    return JsonResponse({"object": "list", "data": data,
                         "note": "Mouvements comptables internes ; INDPNS ne détient pas les fonds."})


@api_view(["POST"])
def webhook_endpoints(request):
    url = str(request.json.get("url", "")).strip()
    error = validate_webhook_url(url) if url else "url est obligatoire."
    if error:
        return _err(400, "invalid_request", error)
    m = request.merchant
    m.webhook_url = url
    m.save(update_fields=["webhook_url"])
    secret = m.rotate_webhook_secret()
    audit(request, "webhook.api", url, m)
    return JsonResponse({"object": "webhook_endpoint", "url": url, "secret": secret}, status=201)


@api_view(["POST"])
def payment_intent_cancel(request, pk):
    p = Payment.objects.filter(pk=pk, merchant=request.merchant).first()
    if not p:
        return _err(404, "invalid_request", "Paiement introuvable.")
    return JsonResponse(serialize_payment(cancel_payment(p)))
