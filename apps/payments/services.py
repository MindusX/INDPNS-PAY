"""Cœur métier : création de paiements, traitement des événements PSP, remboursements, webhooks sortants."""
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.ledger.models import LedgerAccount
from apps.ledger.services import get_account, post_journal

from .models import Payment, PaymentAttempt, ProviderEvent, Refund, WebhookEvent
from .providers import ProviderError, get_provider


class PaymentError(Exception):
    def __init__(self, message, code="invalid_request"):
        super().__init__(message)
        self.code = code


# ---------- Paiements ----------
def compute_fee(amount):
    return min(amount, amount * settings.PLATFORM_FEE_BPS // 10000 + settings.PLATFORM_FEE_FIXED)


def validate_amount(amount, currency):
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise PaymentError("amount doit être un entier en unités mineures (centimes).")
    if amount < 1 or amount > settings.MAX_AMOUNT_MINOR:
        raise PaymentError("amount hors limites.")
    if currency not in settings.SUPPORTED_CURRENCIES:
        raise PaymentError(f"Devise non supportée : {currency}. Supportées : {', '.join(settings.SUPPORTED_CURRENCIES)}.")


def create_payment(merchant, *, amount, currency, mode="test", reference="", description="", customer_email="",
                   idempotency_key=None, success_url="", cancel_url="", metadata=None):
    currency = (currency or "").upper()
    validate_amount(amount, currency)
    if merchant.status == merchant.SUSPENDED:
        raise PaymentError("Compte suspendu.", "account_suspended")
    if mode == "live" and not merchant.live_enabled:
        raise PaymentError("Le mode live n'est pas activé pour ce compte.", "live_mode_disabled")
    if idempotency_key:
        existing = Payment.objects.filter(merchant=merchant, idempotency_key=idempotency_key).first()
        if existing:
            return existing, False
    provider = get_provider(settings.DEFAULT_PROVIDER)
    try:
        with transaction.atomic():
            payment = Payment(merchant=merchant, mode=mode, amount=amount, currency=currency, reference=reference[:120],
                              description=description[:255], customer_email=customer_email,
                              idempotency_key=idempotency_key or None, success_url=success_url, cancel_url=cancel_url,
                              metadata=metadata or {}, provider=provider.name)
            session = provider.create_session(payment)
            payment.provider_ref = session["provider_ref"]
            payment.save()
            emit_event(payment.merchant, "payment.created", payment)
    except IntegrityError:  # course sur la clé d'idempotence
        return Payment.objects.get(merchant=merchant, idempotency_key=idempotency_key), False
    except ProviderError as e:
        raise PaymentError(str(e), "provider_error")
    return payment, True


def checkout_url(payment):
    return f"{settings.SITE_URL}/pay/{payment.id}/?cs={payment.client_secret}"


def serialize_payment(p):
    return {
        "id": p.id, "object": "payment_intent", "amount": p.amount, "currency": p.currency.lower(),
        "status": p.status, "reference": p.reference, "description": p.description,
        "customer_email": p.customer_email, "fee": p.fee_amount, "amount_refunded": p.refunded_amount,
        "livemode": p.mode == "live", "metadata": p.metadata, "failure_code": p.failure_code or None,
        "checkout_url": checkout_url(p) if p.status in (Payment.REQUIRES_PAYMENT_METHOD, Payment.REQUIRES_CONFIRMATION) else None,
        "created": int(p.created_at.timestamp()),
    }


def serialize_refund(r):
    return {"id": r.id, "object": "refund", "payment_intent": r.payment_id, "amount": r.amount,
            "currency": r.payment.currency.lower(), "status": r.status, "reason": r.reason,
            "created": int(r.created_at.timestamp())}


def start_attempt(payment, card_last4=""):
    with transaction.atomic():
        p = Payment.objects.select_for_update().get(pk=payment.pk)
        if p.status not in (Payment.REQUIRES_PAYMENT_METHOD, Payment.REQUIRES_CONFIRMATION, Payment.FAILED):
            raise PaymentError("Ce paiement ne peut plus être payé.", "payment_not_payable")
        p.status = Payment.PROCESSING
        p.failure_code = ""
        p.save(update_fields=["status", "failure_code", "updated_at"])
        attempt = PaymentAttempt.objects.create(payment=p, provider=p.provider, card_last4=card_last4)
        emit_event(p.merchant, "payment.processing", p)
    return attempt


# ---------- Événements du PSP (webhook entrant) ----------
def handle_provider_event(provider_name, body: bytes, signature: str):
    """Vérifie, déduplique (idempotence) puis applique un événement PSP. Retourne (ok, message)."""
    provider = get_provider(provider_name)
    try:
        event = provider.verify_event(body, signature)
    except ProviderError as e:
        return False, str(e)
    try:
        with transaction.atomic():
            ProviderEvent.objects.create(event_id=event["id"], provider=provider_name, type=event["type"], payload=event)
    except IntegrityError:
        return True, "déjà traité"
    payment = Payment.objects.filter(pk=event.get("payment_id")).first()
    if not payment:
        return True, "paiement inconnu (ignoré)"
    if event["type"] == "payment.succeeded":
        mark_succeeded(payment, event.get("provider_ref", ""))
    elif event["type"] == "payment.failed":
        mark_failed(payment, event.get("failure_code", "unknown"))
    return True, "ok"


def _merchant_accounts(merchant):
    payable = get_account(f"merchant:{merchant.id}:payable", f"Dû à {merchant.business_name} (via PSP)", LedgerAccount.LIABILITY)
    return payable


def mark_succeeded(payment, provider_ref=""):
    with transaction.atomic():
        p = Payment.objects.select_for_update().get(pk=payment.pk)
        if p.status == Payment.SUCCEEDED:
            return p
        fee = compute_fee(p.amount)
        p.status = Payment.SUCCEEDED
        p.fee_amount = fee
        p.failure_code = ""
        if provider_ref:
            p.provider_ref = provider_ref
        p.save()
        p.attempts.filter(status="processing").update(status="succeeded")
        receivable = get_account("psp:receivable", "Créances sur PSP", LedgerAccount.ASSET)
        fees = get_account("revenue:fees", "Revenus : frais de service INDPNS", LedgerAccount.REVENUE)
        post_journal(source_type="payment", source_id=f"{p.id}:succeeded", memo=f"Paiement {p.id}", currency=p.currency,
                     lines=[(receivable, p.amount, 0), (_merchant_accounts(p.merchant), 0, p.amount - fee), (fees, 0, fee)])
        emit_event(p.merchant, "payment.succeeded", p)
    return p


def mark_failed(payment, code):
    with transaction.atomic():
        p = Payment.objects.select_for_update().get(pk=payment.pk)
        if p.status in (Payment.SUCCEEDED, Payment.FAILED):
            return p
        p.status = Payment.FAILED
        p.failure_code = code[:60]
        p.save()
        p.attempts.filter(status="processing").update(status="failed", failure_code=code[:60])
        emit_event(p.merchant, "payment.failed", p)
    return p


def cancel_payment(payment):
    with transaction.atomic():
        p = Payment.objects.select_for_update().get(pk=payment.pk)
        if p.status == Payment.CANCELED:
            return p
        if p.status not in (Payment.REQUIRES_PAYMENT_METHOD, Payment.REQUIRES_CONFIRMATION, Payment.FAILED):
            raise PaymentError("Seul un paiement non réglé peut être annulé.", "payment_not_cancelable")
        p.status = Payment.CANCELED
        p.save(update_fields=["status", "updated_at"])
        emit_event(p.merchant, "payment.canceled", p)
    return p


# ---------- Remboursements ----------
def create_refund(payment, amount=None, reason=""):
    with transaction.atomic():
        p = Payment.objects.select_for_update().get(pk=payment.pk)
        if p.status != Payment.SUCCEEDED:
            raise PaymentError("Seul un paiement réussi peut être remboursé.", "payment_not_refundable")
        amount = p.refundable if amount is None else amount
        if not isinstance(amount, int) or isinstance(amount, bool) or amount < 1 or amount > p.refundable:
            raise PaymentError(f"Montant invalide. Remboursable : {p.refundable}.")
        refund = Refund.objects.create(payment=p, amount=amount, reason=reason[:120])
        emit_event(p.merchant, "refund.created", p, extra=serialize_refund(refund))
        ok = get_provider(p.provider).refund(p, amount)
        if not ok:
            refund.status = "failed"
            refund.save(update_fields=["status"])
            emit_event(p.merchant, "refund.failed", p, extra=serialize_refund(refund))
            return refund
        refund.status = "succeeded"
        refund.save(update_fields=["status"])
        p.refunded_amount += amount
        p.save(update_fields=["refunded_amount", "updated_at"])
        receivable = get_account("psp:receivable", "Créances sur PSP", LedgerAccount.ASSET)
        post_journal(source_type="refund", source_id=refund.id, memo=f"Remboursement {refund.id}", currency=p.currency,
                     lines=[(_merchant_accounts(p.merchant), amount, 0), (receivable, 0, amount)])
        emit_event(p.merchant, "refund.succeeded", p, extra=serialize_refund(refund))
    return refund


# ---------- Webhooks sortants (outbox) ----------
def emit_event(merchant, type_, payment, extra=None):
    event = WebhookEvent(merchant=merchant, payment=payment, type=type_, next_attempt_at=timezone.now())
    obj = extra if extra is not None else serialize_payment(payment)
    event.payload = {"id": event.id, "object": "event", "type": type_, "created": int(time.time()), "data": {"object": obj}}
    event.save()
    transaction.on_commit(lambda: deliver_event(WebhookEvent.objects.get(pk=event.pk)))
    return event


def sign_payload(secret, body: bytes, ts: int):
    mac = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v1={mac}"


def deliver_event(event):
    m = event.merchant
    if event.status == WebhookEvent.DELIVERED:
        return event
    if not m.webhook_url:
        event.status = WebhookEvent.NO_ENDPOINT
        event.save(update_fields=["status"])
        return event
    body = json.dumps(event.payload, separators=(",", ":")).encode()
    ts = int(time.time())
    req = urllib.request.Request(m.webhook_url, data=body, method="POST", headers={
        "Content-Type": "application/json", "User-Agent": "INDPNS-Pay-Webhooks/1.0",
        "INDPNS-Signature": sign_payload(m.webhook_secret, body, ts), "INDPNS-Event-Id": event.id})
    event.attempts += 1
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            event.last_status_code = resp.status
            ok = 200 <= resp.status < 300
        event.last_error = "" if ok else f"HTTP {resp.status}"
    except urllib.error.HTTPError as e:
        event.last_status_code, event.last_error, ok = e.code, f"HTTP {e.code}", False
    except Exception as e:  # réseau, DNS, timeout
        event.last_status_code, event.last_error, ok = None, str(e)[:300], False
    if ok:
        event.status, event.delivered_at, event.next_attempt_at = WebhookEvent.DELIVERED, timezone.now(), None
    elif event.attempts >= settings.WEBHOOK_MAX_ATTEMPTS:
        event.status, event.next_attempt_at = WebhookEvent.FAILED, None  # dead-letter : rejeu manuel
    else:
        event.status = WebhookEvent.PENDING
        event.next_attempt_at = timezone.now() + timedelta(seconds=min(30 * 2 ** event.attempts, 6 * 3600))
    event.save()
    return event
