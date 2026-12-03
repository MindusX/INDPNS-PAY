from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.conf import settings

from apps.ledger.models import Entry
from apps.merchants.models import audit

from .models import Payment, WebhookEvent
from .services import PaymentError, checkout_url, create_payment, create_refund, deliver_event


def _major_to_minor(value):
    try:
        d = (Decimal(value.replace(",", ".")) * 100).quantize(Decimal("1"))
    except (InvalidOperation, AttributeError):
        raise PaymentError("Montant invalide.")
    return int(d)


@login_required
def overview(request):
    m = request.user.merchant
    since = timezone.now() - timedelta(days=30)
    qs = Payment.objects.filter(merchant=m, created_at__gte=since)
    volume = list(qs.filter(status="succeeded").values("currency").annotate(total=Sum("amount"), n=Count("id")))
    ok = qs.filter(status="succeeded").count()
    ko = qs.filter(status="failed").count()
    rate = round(100 * ok / (ok + ko), 1) if (ok + ko) else None
    alerts = []
    if m.status == m.PENDING:
        alerts.append("Votre entreprise est en cours de vérification (KYB). Le mode live reste indisponible.")
    if not m.webhook_url:
        alerts.append("Aucun endpoint de webhook configuré : confirmez vos paiements côté serveur via les webhooks.")
    return render(request, "dashboard/overview.html", {
        "page": "overview", "merchant": m, "volume": volume, "success_rate": rate, "ok": ok, "ko": ko,
        "recent": Payment.objects.filter(merchant=m)[:8], "alerts": alerts})


@login_required
def payments_list(request):
    qs = Payment.objects.filter(merchant=request.user.merchant)
    status = request.GET.get("status", "")
    if status:
        qs = qs.filter(status=status)
    return render(request, "dashboard/payments.html", {
        "page": "payments", "payments": qs[:100], "status": status,
        "statuses": [s for s, _ in Payment.STATUS]})


@login_required
def payment_detail(request, pk):
    p = get_object_or_404(Payment, pk=pk, merchant=request.user.merchant)
    return render(request, "dashboard/payment_detail.html", {
        "page": "payments", "p": p, "url": checkout_url(p), "attempts": p.attempts.all(),
        "refunds": p.refunds.all(), "events": p.events.all()})


@login_required
def payment_new(request):
    m = request.user.merchant
    if request.method == "POST":
        try:
            p, _ = create_payment(
                m, amount=_major_to_minor(request.POST.get("amount", "")), currency=request.POST.get("currency", "USD"),
                reference=request.POST.get("reference", ""), description=request.POST.get("description", ""),
                customer_email=request.POST.get("email", ""))
            audit(request, "payment.create", p.id)
            messages.success(request, "Lien de paiement créé.")
            return redirect("payment_detail", pk=p.id)
        except PaymentError as e:
            messages.error(request, str(e))
    return render(request, "dashboard/payment_new.html", {"page": "payments", "currencies": settings.SUPPORTED_CURRENCIES})


@login_required
@require_POST
def payment_refund(request, pk):
    p = get_object_or_404(Payment, pk=pk, merchant=request.user.merchant)
    raw = request.POST.get("amount", "").strip()
    try:
        amount = _major_to_minor(raw) if raw else None
        refund = create_refund(p, amount, request.POST.get("reason", ""))
        audit(request, "refund.create", f"{refund.id} {refund.amount}")
        messages.success(request, f"Remboursement {refund.status}.")
    except PaymentError as e:
        messages.error(request, str(e))
    return redirect("payment_detail", pk=p.id)


@login_required
@require_POST
def event_replay(request, pk):
    ev = get_object_or_404(WebhookEvent, pk=pk, merchant=request.user.merchant)
    ev.status, ev.attempts = WebhookEvent.PENDING, 0
    ev.save(update_fields=["status", "attempts"])
    deliver_event(ev)
    audit(request, "webhook.replay", ev.id)
    return redirect(request.POST.get("next") or "events")


@login_required
def events(request):
    return render(request, "dashboard/events.html", {
        "page": "events", "events": WebhookEvent.objects.filter(merchant=request.user.merchant)[:100]})


@login_required
def ledger_view(request):
    m = request.user.merchant
    entries = Entry.objects.filter(account__code=f"merchant:{m.id}:payable").select_related("journal")[:100]
    balances = {}
    for e in Entry.objects.filter(account__code=f"merchant:{m.id}:payable"):
        balances[e.currency] = balances.get(e.currency, 0) + e.credit - e.debit
    return render(request, "dashboard/ledger.html", {"page": "ledger", "entries": entries, "balances": balances})
