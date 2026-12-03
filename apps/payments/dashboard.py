import csv
from datetime import timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q, Sum
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.ledger.models import Entry
from apps.merchants.models import audit

from .models import Payment, Refund, WebhookEvent
from .services import PaymentError, cancel_payment, checkout_url, create_payment, create_refund, deliver_event


def _major_to_minor(value):
    try:
        d = (Decimal(value.replace(",", ".").replace(" ", "")) * 100).quantize(Decimal("1"))
    except (InvalidOperation, AttributeError):
        raise PaymentError("Montant invalide.")
    return int(d)


def _chart(merchant, currency, days=14):
    start = timezone.localdate() - timedelta(days=days - 1)
    rows = (Payment.objects.filter(merchant=merchant, status="succeeded", currency=currency, created_at__date__gte=start)
            .annotate(d=TruncDate("created_at")).values("d").annotate(t=Sum("amount")))
    by = {r["d"]: r["t"] for r in rows}
    vals = [by.get(start + timedelta(days=i), 0) for i in range(days)]
    mx = max(vals) or 1
    bars = []
    for i, v in enumerate(vals):
        h = round(100 * v / mx)
        bars.append({"x": i * 30 + 4, "y": 110 - h, "h": max(h, 1), "v": v, "tx": i * 30 + 15,
                     "label": (start + timedelta(days=i)).strftime("%d/%m"), "show": i % 2 == 0})
    return bars


@login_required
def overview(request):
    m = request.user.merchant
    since = timezone.now() - timedelta(days=30)
    qs = Payment.objects.filter(merchant=m, created_at__gte=since)
    volume = list(qs.filter(status="succeeded").values("currency").annotate(total=Sum("amount"), n=Count("id")))
    fees = qs.filter(status="succeeded").aggregate(f=Sum("fee_amount"))["f"] or 0
    ok = qs.filter(status="succeeded").count()
    ko = qs.filter(status="failed").count()
    pending_events = WebhookEvent.objects.filter(merchant=m, status__in=["pending", "failed"]).count()
    rate = round(100 * ok / (ok + ko), 1) if (ok + ko) else None
    cur = request.GET.get("cur") or (volume[0]["currency"] if volume else settings.SUPPORTED_CURRENCIES[0])
    alerts = []
    if m.status == m.PENDING:
        alerts.append("Votre entreprise est en cours de vérification (KYB). Le mode live reste indisponible.")
    if not m.webhook_url:
        alerts.append("Aucun endpoint de webhook configuré : confirmez vos paiements côté serveur via les webhooks.")
    if pending_events:
        alerts.append(f"{pending_events} webhook(s) non livré(s) : consultez le journal des webhooks.")
    steps = [("Créer votre compte", True, None),
             ("Générer une clé API", m.keys.filter(revoked_at__isnull=True).exists(), "developers"),
             ("Configurer un webhook", bool(m.webhook_url), "developers"),
             ("Créer un premier paiement", Payment.objects.filter(merchant=m).exists(), "payment_new"),
             ("Recevoir un paiement réussi", Payment.objects.filter(merchant=m, status="succeeded").exists(), "payments")]
    done = sum(1 for x in steps if x[1])
    return render(request, "dashboard/overview.html", {"steps": steps, "steps_done": done, "steps_pct": round(100 * done / len(steps)),
        "page": "overview", "merchant": m, "volume": volume, "success_rate": rate, "ok": ok, "ko": ko,
        "fees": fees, "cur": cur, "bars": _chart(m, cur), "currencies": settings.SUPPORTED_CURRENCIES,
        "recent": Payment.objects.filter(merchant=m)[:8], "alerts": alerts})


def _csv_safe(v):
    v = str(v)
    return "'" + v if v[:1] in "=+-@" else v


@login_required
def payments_list(request):
    qs = Payment.objects.filter(merchant=request.user.merchant)
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    cur = request.GET.get("currency", "")
    if q:
        qs = qs.filter(Q(id__icontains=q) | Q(reference__icontains=q) | Q(customer_email__icontains=q) | Q(provider_ref__icontains=q))
    if status:
        qs = qs.filter(status=status)
    if cur:
        qs = qs.filter(currency=cur)
    if request.GET.get("export") == "csv":
        resp = HttpResponse(content_type="text/csv; charset=utf-8")
        resp["Content-Disposition"] = 'attachment; filename="paiements.csv"'
        w = csv.writer(resp)
        w.writerow(["id", "date", "statut", "montant", "devise", "frais", "rembourse", "reference", "email"])
        for p in qs[:5000]:
            w.writerow([p.id, p.created_at.isoformat(), p.status, p.amount / 100, p.currency, p.fee_amount / 100,
                        p.refunded_amount / 100, _csv_safe(p.reference), _csv_safe(p.customer_email)])
        audit(request, "payments.export", f"{qs.count()} lignes")
        return resp
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "dashboard/payments.html", {
        "page": "payments", "payments": page, "q": q, "status": status, "cur": cur, "qs": params.urlencode(),
        "statuses": [s for s, _ in Payment.STATUS], "currencies": settings.SUPPORTED_CURRENCIES})


@login_required
def payment_detail(request, pk):
    p = get_object_or_404(Payment, pk=pk, merchant=request.user.merchant)
    return render(request, "dashboard/payment_detail.html", {
        "page": "payments", "p": p, "url": checkout_url(p), "attempts": p.attempts.all(),
        "refunds": p.refunds.all(), "events": list(p.events.all())[::-1],
        "cancelable": p.status in (Payment.REQUIRES_PAYMENT_METHOD, Payment.REQUIRES_CONFIRMATION, Payment.FAILED)})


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
def payment_cancel(request, pk):
    p = get_object_or_404(Payment, pk=pk, merchant=request.user.merchant)
    try:
        cancel_payment(p)
        audit(request, "payment.cancel", p.id)
        messages.success(request, "Paiement annulé.")
    except PaymentError as e:
        messages.error(request, str(e))
    return redirect("payment_detail", pk=p.id)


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
def refunds_list(request):
    qs = Refund.objects.filter(payment__merchant=request.user.merchant).select_related("payment")
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/refunds.html", {"page": "refunds", "refunds": page})


@login_required
def customers(request):
    rows = (Payment.objects.filter(merchant=request.user.merchant).exclude(customer_email="")
            .values("customer_email", "currency")
            .annotate(n=Count("id"), total=Sum("amount", filter=Q(status="succeeded")), last=Max("created_at"))
            .order_by("-last"))
    page = Paginator(rows, 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/customers.html", {"page": "customers", "rows": page})


@login_required
@require_POST
def event_replay(request, pk):
    ev = get_object_or_404(WebhookEvent, pk=pk, merchant=request.user.merchant)
    ev.status, ev.attempts = WebhookEvent.PENDING, 0
    ev.save(update_fields=["status", "attempts"])
    deliver_event(ev)
    audit(request, "webhook.replay", ev.id)
    return redirect("events")


@login_required
def events(request):
    status = request.GET.get("status", "")
    qs = WebhookEvent.objects.filter(merchant=request.user.merchant)
    if status:
        qs = qs.filter(status=status)
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/events.html", {"page": "events", "events": page, "status": status})


@login_required
def event_detail(request, pk):
    import json
    ev = get_object_or_404(WebhookEvent, pk=pk, merchant=request.user.merchant)
    return render(request, "dashboard/event_detail.html", {"page": "events", "e": ev, "body": json.dumps(ev.payload, indent=2, ensure_ascii=False)})


@login_required
def ledger_view(request):
    m = request.user.merchant
    acc = Entry.objects.filter(account__code=f"merchant:{m.id}:payable")
    balances = {}
    for e in acc:
        balances[e.currency] = balances.get(e.currency, 0) + e.credit - e.debit
    page = Paginator(acc.select_related("journal"), 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/ledger.html", {"page": "ledger", "entries": page, "balances": balances})
