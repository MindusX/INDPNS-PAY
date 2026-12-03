from decimal import Decimal

from django import template

register = template.Library()


@register.filter
def money(amount, currency=""):
    try:
        value = Decimal(int(amount)) / 100
    except (TypeError, ValueError):
        return ""
    return f"{value:,.2f} {str(currency).upper()}".replace(",", " ").strip()


@register.filter
def badge(status):
    return {"succeeded": "ok", "delivered": "ok", "verified": "ok", "failed": "bad", "canceled": "bad",
            "suspended": "bad", "processing": "warn", "pending": "warn"}.get(status, "")
