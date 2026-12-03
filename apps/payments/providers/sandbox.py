"""Adaptateur SANDBOX : simule un PSP hébergé (page de paiement + webhooks signés).
Aucun fonds réel n'est jamais déplacé. Ne fonctionne qu'en mode test."""
import hashlib
import hmac
import json
import secrets
import time

from django.conf import settings

from .base import Provider, ProviderError

TEST_CARDS = {
    "4242424242424242": None,                       # succès
    "4000000000000002": "card_declined",
    "4000000000009995": "insufficient_funds",
    "4000000000000069": "expired_card",
}


def sign(body: bytes, ts: int) -> str:
    mac = hmac.new(settings.PROVIDER_WEBHOOK_SECRET.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={ts},v1={mac}"


class SandboxProvider(Provider):
    name = "sandbox"

    def create_session(self, payment):
        if payment.mode != "test":
            raise ProviderError("Le PSP sandbox n'accepte que le mode test.")
        return {
            "provider_ref": "sbx_" + secrets.token_hex(8),
            "checkout_url": f"{settings.SITE_URL}/pay/{payment.id}/?cs={payment.client_secret}",
        }

    def charge(self, card_number: str):
        """Retourne un code d'échec ou None. Le numéro n'est ni journalisé ni stocké."""
        n = "".join(ch for ch in card_number if ch.isdigit())
        if n in TEST_CARDS:
            return TEST_CARDS[n]
        return "invalid_test_card"

    def build_event(self, payment, failure_code):
        body = json.dumps({
            "id": "pevt_" + secrets.token_hex(10),
            "type": "payment.failed" if failure_code else "payment.succeeded",
            "payment_id": payment.id,
            "provider_ref": payment.provider_ref,
            "failure_code": failure_code or "",
            "created": int(time.time()),
        }).encode()
        return body, sign(body, int(time.time()))

    def verify_event(self, body, signature):
        try:
            parts = dict(p.split("=", 1) for p in signature.split(","))
            ts, v1 = int(parts["t"]), parts["v1"]
        except (ValueError, KeyError):
            raise ProviderError("Signature mal formée.")
        expected = sign(body, ts).split("v1=")[1]
        if not hmac.compare_digest(expected, v1):
            raise ProviderError("Signature invalide.")
        if abs(time.time() - ts) > 300:
            raise ProviderError("Horodatage hors tolérance (anti-rejeu).")
        return json.loads(body)

    def refund(self, payment, amount):
        return True
