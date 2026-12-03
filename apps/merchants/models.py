import hashlib
import secrets

from django.conf import settings
from django.db import models


class Merchant(models.Model):
    PENDING, VERIFIED, SUSPENDED = "pending", "verified", "suspended"
    STATUS = [(PENDING, "En vérification"), (VERIFIED, "Vérifié"), (SUSPENDED, "Suspendu")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="merchant")
    business_name = models.CharField(max_length=200)
    country = models.CharField(max_length=2)
    status = models.CharField(max_length=12, choices=STATUS, default=PENDING)
    website = models.URLField(blank=True)
    support_email = models.EmailField(blank=True)
    webhook_url = models.URLField(blank=True)
    webhook_secret = models.CharField(max_length=80, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.business_name

    @property
    def live_enabled(self):
        return settings.LIVE_MODE_ENABLED and self.status == self.VERIFIED

    def rotate_webhook_secret(self):
        self.webhook_secret = "whsec_" + secrets.token_urlsafe(32)
        self.save(update_fields=["webhook_secret"])
        return self.webhook_secret


class ApiKey(models.Model):
    merchant = models.ForeignKey(Merchant, on_delete=models.CASCADE, related_name="keys")
    mode = models.CharField(max_length=4, choices=[("test", "Test"), ("live", "Live")], default="test")
    prefix = models.CharField(max_length=20)
    last4 = models.CharField(max_length=4)
    key_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    @staticmethod
    def hash(raw):
        return hashlib.sha256(raw.encode()).hexdigest()

    @classmethod
    def issue(cls, merchant, mode="test"):
        """Retourne (objet, clé brute). La clé brute n'est jamais stockée."""
        raw = f"sk_{mode}_" + secrets.token_urlsafe(32)
        obj = cls.objects.create(merchant=merchant, mode=mode, prefix=raw[:12], last4=raw[-4:], key_hash=cls.hash(raw))
        return obj, raw

    def __str__(self):
        return f"{self.prefix}…{self.last4}"


class AuditLog(models.Model):
    """Journal d'audit applicatif (append-only par convention : pas d'édition via l'admin)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    merchant = models.ForeignKey(Merchant, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    detail = models.CharField(max_length=500, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]


def audit(request, action, detail="", merchant=None):
    user = getattr(request, "user", None)
    if user is not None and not user.is_authenticated:
        user = None
    if merchant is None and user is not None:
        merchant = getattr(user, "merchant", None)
    ip = request.META.get("HTTP_X_FORWARDED_FOR", request.META.get("REMOTE_ADDR", "")).split(",")[0].strip() or None
    AuditLog.objects.create(user=user, merchant=merchant, action=action, detail=detail[:500], ip=ip)
