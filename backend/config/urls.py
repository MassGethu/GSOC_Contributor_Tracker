"""Top-level URLs. Each app owns its own urls.py — add routes there, not here."""
from django.contrib import admin
from django.templatetags.static import static
from django.urls import include, path
from django.views.generic import RedirectView

from .views import healthz

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="web:members"), name="home"),
    path("favicon.ico", RedirectView.as_view(url=static("web/favicon.svg"), permanent=True)),
    path("admin/", admin.site.urls),
    path("accounts/", include("allauth.urls")),        # B3 — GitHub OAuth callback lives here
    path("healthz/", healthz, name="healthz"),          # host health checks / staging smoke test
    path("api/v1/", include("api.urls")),              # B2, B6 — API.md §3
    path("dashboard/", include("web.urls")),           # B3, B5, M2 — API.md §7
]
