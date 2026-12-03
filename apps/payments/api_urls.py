from django.urls import path
from . import api

urlpatterns = [
    path("payment-intents", api.payment_intents_create),
    path("payment-intents/list", api.payment_intents_list),
    path("payment-intents/<str:pk>", api.payment_intent_detail),
    path("refunds", api.refunds_create),
    path("balance-transactions", api.balance_transactions),
    path("webhook-endpoints", api.webhook_endpoints),
]
