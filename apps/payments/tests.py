import json

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from apps.ledger.models import Entry, ImmutableError
from apps.ledger.services import UnbalancedJournal, get_account, post_journal
from apps.merchants.models import ApiKey, Merchant
from apps.payments.models import Payment
from apps.payments.providers import get_provider
from apps.payments.services import PaymentError, create_payment, create_refund, handle_provider_event


def make_merchant():
    u = get_user_model().objects.create_user("m@example.com", "m@example.com", "pw-long-enough-1")
    m = Merchant.objects.create(user=u, business_name="Boutique", country="DO")
    m.rotate_webhook_secret()
    return m


class LedgerTests(TestCase):
    def test_unbalanced_rejected(self):
        a = get_account("a", "A", "asset")
        with self.assertRaises(UnbalancedJournal):
            post_journal(source_type="t", source_id="1", memo="", currency="USD", lines=[(a, 10, 0)])

    def test_entries_immutable(self):
        a, b = get_account("a", "A", "asset"), get_account("b", "B", "liability")
        post_journal(source_type="t", source_id="2", memo="", currency="USD", lines=[(a, 10, 0), (b, 0, 10)])
        with self.assertRaises(ImmutableError):
            Entry.objects.all().delete()


class PaymentFlowTests(TestCase):
    def setUp(self):
        self.m = make_merchant()

    def _pay(self, payment, card):
        p = get_provider("sandbox")
        failure = p.charge(card)
        body, sig = p.build_event(payment, failure)
        return handle_provider_event("sandbox", body, sig), body, sig

    def test_success_ledger_and_idempotency(self):
        pay, created = create_payment(self.m, amount=10000, currency="USD", idempotency_key="k1")
        again, created2 = create_payment(self.m, amount=10000, currency="USD", idempotency_key="k1")
        self.assertTrue(created and not created2 and pay.pk == again.pk)
        (ok, _), body, sig = self._pay(pay, "4242424242424242")
        self.assertTrue(ok)
        pay.refresh_from_db()
        self.assertEqual(pay.status, "succeeded")
        self.assertEqual(sum(e.debit for e in Entry.objects.all()), sum(e.credit for e in Entry.objects.all()))
        handle_provider_event("sandbox", body, sig)  # rejeu : sans effet
        self.assertEqual(Entry.objects.count(), 3)

    def test_decline(self):
        pay, _ = create_payment(self.m, amount=500, currency="USD")
        self._pay(pay, "4000000000000002")
        pay.refresh_from_db()
        self.assertEqual((pay.status, pay.failure_code), ("failed", "card_declined"))

    def test_bad_signature(self):
        pay, _ = create_payment(self.m, amount=500, currency="USD")
        body, _ = get_provider("sandbox").build_event(pay, None)
        ok, _ = handle_provider_event("sandbox", body, "t=1,v1=deadbeef")
        self.assertFalse(ok)

    def test_refund_limits(self):
        pay, _ = create_payment(self.m, amount=1000, currency="USD")
        self._pay(pay, "4242424242424242")
        pay.refresh_from_db()
        create_refund(pay, 400)
        with self.assertRaises(PaymentError):
            create_refund(pay, 700)
        create_refund(pay)
        pay.refresh_from_db()
        self.assertEqual(pay.refunded_amount, 1000)

    def test_validation(self):
        with self.assertRaises(PaymentError):
            create_payment(self.m, amount=10.5, currency="USD")
        with self.assertRaises(PaymentError):
            create_payment(self.m, amount=100, currency="XXX")


class ApiTests(TestCase):
    def setUp(self):
        self.m = make_merchant()
        _, self.raw = ApiKey.issue(self.m, "test")
        self.h = {"HTTP_AUTHORIZATION": f"Bearer {self.raw}"}

    def test_auth_required(self):
        self.assertEqual(self.client.post("/v1/payment-intents", "{}", content_type="application/json").status_code, 401)

    def test_idempotency_key_required(self):
        r = self.client.post("/v1/payment-intents", json.dumps({"amount": 100, "currency": "USD"}),
                             content_type="application/json", **self.h)
        self.assertEqual(r.status_code, 400)

    def test_create_and_get(self):
        r = self.client.post("/v1/payment-intents", json.dumps({"amount": 2500, "currency": "USD"}),
                             content_type="application/json", HTTP_IDEMPOTENCY_KEY="a1", **self.h)
        self.assertEqual(r.status_code, 201)
        pid = r.json()["id"]
        self.assertEqual(self.client.get(f"/v1/payment-intents/{pid}", **self.h).json()["amount"], 2500)
