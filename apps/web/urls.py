from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("pricing/", views.pricing, name="pricing"),
    path("availability/", views.availability, name="availability"),
    path("security/", views.security, name="security"),
    path("status/", views.status, name="status"),
    path("docs/", views.docs, name="docs"),
    path("docs/<slug:slug>/", views.docs_page, name="docs_page"),
    path("products/", views.products, name="products"),
    path("products/<slug:slug>/", views.product, name="product"),
    path("about/", views.about, name="about"),
    path("compliance/", views.compliance, name="compliance"),
    path("roadmap/", views.roadmap, name="roadmap"),
    path("faq/", views.faq, name="faq"),
    path("glossary/", views.glossary, name="glossary"),
    path("contact/", views.contact, name="contact"),
    path("terms/", views.terms, name="terms"),
    path("privacy/", views.privacy, name="privacy"),
    path("healthz", views.healthz),
    path("robots.txt", views.robots),
    path("sitemap.txt", views.sitemap),
]
