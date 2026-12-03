from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.utils.crypto import constant_time_compare

from .models import Payment
from .providers import ProviderError, get_provider
from .services import PaymentError, handle_provider_event, start_attempt


def _load(request, pk):
    p = get_object_or_404(Payment, pk=pk)
    cs = request.GET.get("cs") or request.POST.get("cs", "")
    if not constant_time_compare(cs, p.client_secret):
        return None
    return p


def pay(request, pk):
    p = _load(request, pk)
    if p is None:
        return HttpResponse("Lien de paiement invalide.", status=403)
    return render(request, "checkout/pay.html", {"p": p, "cs": p.client_secret, "payable": p.status in (
        Payment.REQUIRES_PAYMENT_METHOD, Payment.REQUIRES_CONFIRMATION, Payment.FAILED)})


@require_POST
def pay_submit(request, pk):
    """Page SANDBOX : simule le formulaire hébergé du PSP. Le numéro de carte n'est jamais stocké."""
    p = _load(request, pk)
    if p is None:
        return HttpResponse("Lien de paiement invalide.", status=403)
    if p.mode != "test":
        return HttpResponseBadRequest("Le checkout sandbox n'accepte que le mode test.")
    provider = get_provider(p.provider)
    number = "".join(ch for ch in request.POST.get("card_number", "") if ch.isdigit())
    try:
        start_attempt(p, card_last4=number[-4:])
    except PaymentError as e:
        return render(request, "checkout/pay.html", {"p": p, "cs": p.client_secret, "error": str(e), "payable": False})
    failure = provider.charge(number)
    body, signature = provider.build_event(p, failure)
    handle_provider_event(provider.name, body, signature)  # même chemin que le webhook d'un vrai PSP
    return redirect(f"/pay/{p.id}/result/?cs={p.client_secret}")


def result(request, pk):
    p = _load(request, pk)
    if p is None:
        return HttpResponse("Lien de paiement invalide.", status=403)
    return render(request, "checkout/result.html", {"p": p})


@csrf_exempt
@require_POST
def provider_webhook(request, name):
    sig = request.headers.get("INDPNS-Provider-Signature", "")
    try:
        ok, msg = handle_provider_event(name, request.body, sig)
    except ProviderError as e:
        return HttpResponse(str(e), status=400)
    return HttpResponse(msg, status=200 if ok else 400)
