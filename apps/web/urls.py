from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("pricing/", views.pricing, name="pricing"),
    path("availability/", views.availability, name="availability"),
    path("security/", views.security, name="security"),
    path("status/", views.status, name="status"),
    path("docs/", views.docs, name="docs"),
]
