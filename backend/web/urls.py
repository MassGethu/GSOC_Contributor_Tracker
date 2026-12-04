"""Routes under /dashboard/ — docs/API.md §7. Login required on every page except
the privacy page, which anyone can read before signing up.

    ""                   named table, alphabetical        B5
    students/<name>/     7-day chart by source            B5
    season/              the whole season, week by week   Season view
    mentor/…             mentors only: who needs me, the cohort, student files  A1–D3
    sign-in/             sign in with GitHub              B3
    start/               next onboarding step             B3
    privacy/             what we collect + consent        M2
    settings/            -> settings/repos/               B5
    settings/repos/      register GSoC repo(s)            B3
    settings/token/      ingest token (after consent)     M2
    settings/delete/     delete my data                   M2
    settings/hackatime/  connect / disconnect Hackatime   B4
    documents/…          PR documentation (Google Doc links) D1
    notes/save/          this week's note (what I did)                  J4
    help/                ask a mentor for help with a hitch
    help/<id>/withdraw/  take back your own open request
"""
from django.urls import path
from django.views.generic import RedirectView

from . import document_views, mentor_views, note_views, views

app_name = "web"

urlpatterns = [
    path("", views.members, name="members"),
    path("students/<str:username>/", views.member, name="member"),
    path("season/", views.season, name="season"),
    path("mentor/", mentor_views.home, name="mentor"),
    path("mentor/students/<str:username>/", mentor_views.student_file, name="mentor-student"),
    path("mentor/students/<str:username>/notes/add/", mentor_views.note_add,
         name="mentor-note-add"),
    path("mentor/notes/<int:note_id>/delete/", mentor_views.note_delete,
         name="mentor-note-delete"),
    path("mentor/help/<int:request_id>/", mentor_views.help_handled, name="mentor-help"),
    path("mentor/help/<int:request_id>/reply/", mentor_views.help_reply, name="mentor-help-reply"),
    path("mentor/weekly-notes/<int:note_id>/reply/", mentor_views.reply, name="mentor-reply"),
    path("mentor/weekly-notes/<int:note_id>/chat/", mentor_views.chat_checked,
         name="mentor-chat-checked"),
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
    path("documents/add/", document_views.document_add, name="document-add"),
    path("documents/<int:doc_id>/delete/", document_views.document_delete,
         name="document-delete"),
    path("notes/save/", note_views.note_save, name="note-save"),
    path("help/", note_views.help_ask, name="help-ask"),
    path("help/<int:request_id>/withdraw/", note_views.help_withdraw, name="help-withdraw"),
]
