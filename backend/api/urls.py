"""Routes under /api/v1/ — docs/API.md §3. Response shapes and status codes must
match the contract exactly.

    me/repos/          GET   Token     B2
    ingest/            POST  Token     B2  (strict schema, grow-in-place upsert)
    public/summary/    GET   none      B6  (aggregates only, cached 10 min, CORS: club site)
"""
from django.urls import path

from .views import IngestView, MeReposView, PublicSummaryView

urlpatterns = [
    path("me/repos/", MeReposView.as_view(), name="me-repos"),
    path("ingest/", IngestView.as_view(), name="ingest"),
    path("public/summary/", PublicSummaryView.as_view(), name="public-summary"),
]
