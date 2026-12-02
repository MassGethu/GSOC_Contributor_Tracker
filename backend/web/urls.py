"""Routes under /dashboard/ — docs/API.md §7. Login required on every page except
the privacy page, which anyone can read before signing up.

    ""                   named table, alphabetical        B5
    students/<name>/     7-day chart by source            B5
    season/              the whole season, week by week   Season view
    sign-in/             sign in with GitHub              B3
    start/               next onboarding step             B3
    privacy/             what we collect + consent        M2
    settings/            -> settings/repos/               B5
    settings/repos/      register GSoC repo(s)            B3
    settings/token/      ingest token (after consent)     M2
    settings/delete/     delete my data                   M2
    settings/hackatime/  connect / disconnect Hackatime   B4
    documents/…          PR documentation PDFs            D1
"""
from django.urls import path
from django.views.generic import RedirectView

from . import document_views, views

app_name = "web"

urlpatterns = [
    path("", views.members, name="members"),
    path("students/<str:username>/", views.member, name="member"),
    path("season/", views.season, name="season"),
    path("sign-in/", views.sign_in, name="sign-in"),
    path("start/", views.start, name="start"),
    path("privacy/", views.privacy, name="privacy"),
    path("settings/", RedirectView.as_view(pattern_name="web:repos"), name="settings"),
    path("settings/repos/", views.repos, name="repos"),
    path("settings/repos/<int:repo_id>/remove/", views.remove_repo, name="remove-repo"),
    path("settings/token/", views.token, name="token"),
    path("settings/token/regenerate/", views.regenerate_token, name="regenerate-token"),
    path("settings/hackatime/", views.hackatime_settings, name="hackatime"),
    path("settings/hackatime/connect/", views.hackatime_connect, name="hackatime-connect"),
    path("settings/hackatime/callback/", views.hackatime_callback, name="hackatime-callback"),
    path("settings/hackatime/disconnect/", views.hackatime_disconnect,
         name="hackatime-disconnect"),
    path("settings/delete/", views.delete_my_data, name="delete"),
    path("documents/new/", document_views.document_new, name="document-new"),
    path("documents/<int:doc_id>/", document_views.document_file, name="document"),
    path("documents/<int:doc_id>/upload/", document_views.document_local_upload,
         name="document-local-upload"),
    path("documents/<int:doc_id>/confirm/", document_views.document_confirm,
         name="document-confirm"),
    path("documents/<int:doc_id>/delete/", document_views.document_delete,
         name="document-delete"),
]
