from django.contrib import admin
from .models import ContactMessage


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "name", "email", "topic", "handled")
    list_filter = ("topic", "handled")
    search_fields = ("name", "email", "message")
