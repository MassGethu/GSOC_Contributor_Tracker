"""Routes under /dashboard/ — docs/API.md §7. Login required on every page except
the privacy page, which anyone can read before signing up.

    ""                   named table, alphabetical        B5
    students/<name>/     7-day chart by source            B5
    sign-in/             sign in with GitHub              B3
    start/               next onboarding step             B3
    privacy/             what we collect + consent        M2
    settings/repos/      register GSoC repo(s)            B3
    settings/token/      ingest token (after consent)     M2
    settings/delete/     delete my data                   M2
    settings/            Hackatime connect                B4
"""
from django.urls import path

from . import views

app_name = "web"

urlpatterns = [
    path("sign-in/", views.sign_in, name="sign-in"),
    path("start/", views.start, name="start"),
    path("privacy/", views.privacy, name="privacy"),
    path("settings/repos/", views.repos, name="repos"),
    path("settings/repos/<int:repo_id>/remove/", views.remove_repo, name="remove-repo"),
    path("settings/token/", views.token, name="token"),
    path("settings/token/regenerate/", views.regenerate_token, name="regenerate-token"),
    path("settings/delete/", views.delete_my_data, name="delete"),
]
