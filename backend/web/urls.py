"""Routes under /dashboard/ — docs/API.md §7. Login required on every page except
the privacy page, which anyone can read before signing up.

    ""                   named table, alphabetical        B5
    students/<name>/     7-day chart by source            B5
    privacy/             what we collect + consent        M2
    settings/token/      ingest token (after consent)     M2
    settings/delete/     delete my data                   M2
    settings/            Hackatime connect                B4
"""
from django.urls import path

from . import views

app_name = "web"

urlpatterns = [
    path("privacy/", views.privacy, name="privacy"),
    path("settings/token/", views.token, name="token"),
    path("settings/token/regenerate/", views.regenerate_token, name="regenerate-token"),
    path("settings/delete/", views.delete_my_data, name="delete"),
]
