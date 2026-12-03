from django.contrib import admin
from .models import ApiKey, AuditLog, Merchant


@admin.register(Merchant)
class MerchantAdmin(admin.ModelAdmin):
    list_display = ("business_name", "country", "status", "created_at")
    list_filter = ("status", "country")
    search_fields = ("business_name", "user__email")
    readonly_fields = ("webhook_secret",)


@admin.register(ApiKey)
class ApiKeyAdmin(admin.ModelAdmin):
    list_display = ("merchant", "mode", "prefix", "last4", "created_at", "revoked_at")
    readonly_fields = ("key_hash",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "merchant", "user", "ip", "detail")
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False
