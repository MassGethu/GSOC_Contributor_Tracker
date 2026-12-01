"""DRF views for /api/v1/ — docs/API.md §3.

Everything requires a token by default (settings.REST_FRAMEWORK); the public
summary (B6) must opt out with AllowAny explicitly.
"""
from django.core.cache import cache
from django.utils import timezone
from django.utils.cache import patch_cache_control
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from tracker.models import Student

from . import ingest, summary


def _consented_student(request) -> tuple[Student | None, Response | None]:
    """The token's student, or a 403 if there's no profile or no consent yet.

    Tokens are only handed out after consent (M2), but a token made in admin could
    skip that page — so ingest refuses data from anyone who hasn't consented.
    """
    student = Student.objects.filter(user=request.user).first()
    if student is None:
        return None, Response({"detail": "no student profile for this account"},
                              status=status.HTTP_403_FORBIDDEN)
    if student.consented_at is None:
        return None, Response({"detail": "consent not given; accept the privacy page first"},
                              status=status.HTTP_403_FORBIDDEN)
    return student, None


class MeReposView(APIView):
    def get(self, request):
        student, denied = _consented_student(request)
        if denied:
            return denied
        return Response({
            "github_username": student.github_username,
            "repos": [{"full_name": r.full_name, "hackatime_project": r.hackatime_project}
                      for r in student.repos.all()],
        })


class IngestView(APIView):
    parser_classes = [JSONParser]   # JSON only: no form posts, no file uploads

    def post(self, request):
        student, denied = _consented_student(request)
        if denied:
            return denied
        try:
            data = request.data
        except ParseError:
            return Response({"errors": {"non_field_errors": ["body must be valid JSON"]}},
                            status=status.HTTP_400_BAD_REQUEST)

        payload, errors = ingest.validate(data)
        if errors:
            return Response({"errors": errors}, status=status.HTTP_400_BAD_REQUEST)

        repo = ingest.find_repo(student, payload.repo)
        if repo is None:
            return Response({"errors": {"repo": ["not registered for this student"]}},
                            status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        counts = ingest.store(student, repo, payload)
        return Response(counts, status=status.HTTP_201_CREATED)


SUMMARY_KEY = "public-summary:v1"
SUMMARY_TTL = 600            # 10 minutes, API.md §3


class PublicSummaryView(APIView):
    """Aggregates for the club website. No auth, read-only, cached here and at the CDN."""
    authentication_classes = []          # ignore cookies: no session, no CSRF, same for all
    permission_classes = [AllowAny]
    http_method_names = ["get", "head", "options"]

    def get(self, request):
        data = cache.get(SUMMARY_KEY)
        if data is None:
            data = summary.build(timezone.now())
            cache.set(SUMMARY_KEY, data, SUMMARY_TTL)
        response = Response(data)
        patch_cache_control(response, public=True, max_age=SUMMARY_TTL)
        return response
