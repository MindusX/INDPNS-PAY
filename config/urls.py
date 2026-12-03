from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "INDPNS Pay — Console interne"
admin.site.site_title = "INDPNS Pay"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("v1/", include("apps.payments.api_urls")),
    path("", include("apps.payments.urls")),
    path("", include("apps.merchants.urls")),
    path("", include("apps.web.urls")),
]
