import secrets

from django.db import models
from django.db.models import Q

from apps.merchants.models import Merchant


def _new(prefix):
    return f"{prefix}_{secrets.token_hex(12)}"


def new_payment_id():
    return _new("pi")


def new_refund_id():
    return _new("re")


def new_event_id():
    return _new("evt")


def new_client_secret():
    return secrets.token_urlsafe(24)


class Payment(models.Model):
    REQUIRES_PAYMENT_METHOD = "requires_payment_method"
    REQUIRES_CONFIRMATION = "requires_confirmation"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELED = "canceled"
    STATUS = [(s, s) for s in (REQUIRES_PAYMENT_METHOD, REQUIRES_CONFIRMATION, PROCESSING, SUCCEEDED, FAILED, CANCELED)]

    id = models.CharField(max_length=40, primary_key=True, default=new_payment_id, editable=False)
    merchant = models.ForeignKey(Merchant, on_delete=models.PROTECT, related_name="payments")
    mode = models.CharField(max_length=4, default="test")
    amount = models.BigIntegerField()  # unités mineures (centimes), jamais de float
    currency = models.CharField(max_length=3)
    status = models.CharField(max_length=30, choices=STATUS, default=REQUIRES_PAYMENT_METHOD)
    reference = models.CharField(max_length=120, blank=True)
    description = models.CharField(max_length=255, blank=True)
    customer_email = models.EmailField(blank=True)
    idempotency_key = models.CharField(max_length=120, null=True, blank=True)
    client_secret = models.CharField(max_length=80, default=new_client_secret, editable=False)
    provider = models.CharField(max_length=30, default="sandbox")
    provider_ref = models.CharField(max_length=80, blank=True)
    success_url = models.URLField(blank=True)
    cancel_url = models.URLField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    fee_amount = models.BigIntegerField(default=0)
    refunded_amount = models.BigIntegerField(default=0)
    failure_code = models.CharField(max_length=60, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(
            fields=["merchant", "idempotency_key"], name="uniq_payment_idempotency",
            condition=Q(idempotency_key__isnull=False))]

    @property
    def net_amount(self):
        return self.amount - self.fee_amount

    @property
    def refundable(self):
        return self.amount - self.refunded_amount if self.status == self.SUCCEEDED else 0

    def __str__(self):
        return self.id


class PaymentAttempt(models.Model):
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name="attempts")
    provider = models.CharField(max_length=30)
    status = models.CharField(max_length=20, default="processing")
    card_last4 = models.CharField(max_length=4, blank=True)  # jamais de PAN complet ni de CVV
    failure_code = models.CharField(max_length=60, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class Refund(models.Model):
    id = models.CharField(max_length=40, primary_key=True, default=new_refund_id, editable=False)
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="refunds")
    amount = models.BigIntegerField()
    status = models.CharField(max_length=20, default="pending")
    reason = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class WebhookEvent(models.Model):
    """Outbox transactionnelle : événements sortants signés, avec retries et journal de livraison."""
    PENDING, DELIVERED, FAILED, NO_ENDPOINT = "pending", "delivered", "failed", "no_endpoint"
    id = models.CharField(max_length=40, primary_key=True, default=new_event_id, editable=False)
    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name="events")
    payment = models.ForeignKey(Payment, null=True, blank=True, on_delete=models.SET_NULL, related_name="events")
    type = models.CharField(max_length=60)
    payload = models.JSONField()
    status = models.CharField(max_length=14, default=PENDING)
    attempts = models.PositiveIntegerField(default=0)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    last_status_code = models.IntegerField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ProviderEvent(models.Model):
    """Événements reçus du PSP — l'unicité de event_id garantit l'idempotence."""
    event_id = models.CharField(max_length=120)
    provider = models.CharField(max_length=30)
    type = models.CharField(max_length=60)
    payload = models.JSONField()
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["provider", "event_id"], name="uniq_provider_event")]
        ordering = ["-received_at"]
