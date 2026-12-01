"""Routes under /api/v1/ — docs/API.md §3. Response shapes and status codes must
match the contract exactly.

    me/repos/          GET   Token     B2
    ingest/            POST  Token     B2  (strict schema, grow-in-place upsert)
    public/summary/    GET   none      B6  (aggregates only; CORS is pre-configured)
"""
from django.urls import path

from .views import IngestView, MeReposView

urlpatterns = [
    path("me/repos/", MeReposView.as_view(), name="me-repos"),
    path("ingest/", IngestView.as_view(), name="ingest"),
]
