from django.contrib import admin
from .models import Entry, Journal, LedgerAccount


class ReadOnly(admin.ModelAdmin):
    def has_add_permission(self, request): return False
    def has_change_permission(self, request, obj=None): return False
    def has_delete_permission(self, request, obj=None): return False


@admin.register(Journal)
class JournalAdmin(ReadOnly):
    list_display = ("id", "source_type", "source_id", "currency", "created_at")
    search_fields = ("source_id", "memo")


@admin.register(Entry)
class EntryAdmin(ReadOnly):
    list_display = ("id", "journal", "account", "debit", "credit", "currency", "created_at")
    list_filter = ("currency", "account")


@admin.register(LedgerAccount)
class LedgerAccountAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "type")
