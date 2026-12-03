from django.urls import path
from . import checkout, dashboard

urlpatterns = [
    path("pay/<str:pk>/", checkout.pay, name="checkout"),
    path("pay/<str:pk>/submit/", checkout.pay_submit, name="checkout_submit"),
    path("pay/<str:pk>/result/", checkout.result, name="checkout_result"),
    path("webhooks/provider/<str:name>/", checkout.provider_webhook),
    path("dashboard/", dashboard.overview, name="dashboard"),
    path("dashboard/payments/", dashboard.payments_list, name="payments"),
    path("dashboard/payments/new/", dashboard.payment_new, name="payment_new"),
    path("dashboard/payments/<str:pk>/", dashboard.payment_detail, name="payment_detail"),
    path("dashboard/payments/<str:pk>/refund/", dashboard.payment_refund, name="payment_refund"),
    path("dashboard/payments/<str:pk>/cancel/", dashboard.payment_cancel, name="payment_cancel"),
    path("dashboard/refunds/", dashboard.refunds_list, name="refunds"),
    path("dashboard/customers/", dashboard.customers, name="customers"),
    path("dashboard/events/", dashboard.events, name="events"),
    path("dashboard/events/<str:pk>/", dashboard.event_detail, name="event_detail"),
    path("dashboard/events/<str:pk>/replay/", dashboard.event_replay, name="event_replay"),
    path("dashboard/ledger/", dashboard.ledger_view, name="ledger"),
]
