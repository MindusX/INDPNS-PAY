from django.contrib import admin
from .models import Payment, PaymentAttempt, ProviderEvent, Refund, WebhookEvent


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "merchant", "amount", "currency", "status", "mode", "created_at")
    list_filter = ("status", "currency", "mode")
    search_fields = ("id", "reference", "provider_ref", "customer_email")
    readonly_fields = [f.name for f in Payment._meta.fields]
    def has_add_permission(self, request): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(WebhookEvent)
class WebhookEventAdmin(admin.ModelAdmin):
    list_display = ("id", "merchant", "type", "status", "attempts", "created_at")
    list_filter = ("status", "type")


admin.site.register([PaymentAttempt, Refund, ProviderEvent])
