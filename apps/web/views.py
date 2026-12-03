from django.conf import settings
from django.shortcuts import render

from apps.payments.models import WebhookEvent


def home(request):
    return render(request, "web/home.html")


def pricing(request):
    return render(request, "web/pricing.html", {"fee_percent": settings.PLATFORM_FEE_BPS / 100})


def availability(request):
    return render(request, "web/availability.html")


def security(request):
    return render(request, "web/security.html")


def status(request):
    pending = WebhookEvent.objects.filter(status="pending").count()
    return render(request, "web/status.html", {"pending": pending})


def docs(request):
    return render(request, "web/docs.html")
