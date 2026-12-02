from django.db import DatabaseError, connection
from django.http import JsonResponse


def healthz(request):
    """Liveness check for the host and for `curl` against staging. Reveals nothing.

    Fails (500) if the shared core/ package wasn't deployed with the app — on Vercel
    it is copied in at build time (vercel_build.py) — or if the database can't be
    reached. Both would otherwise show up only as 500s on the first real request:
    staging once said "ok" here while every page that reads the database failed.
    """
    try:
        import core.intervals  # noqa: F401
    except ImportError:
        return JsonResponse({"status": "error", "detail": "core missing"}, status=500)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except DatabaseError:
        return JsonResponse({"status": "error", "detail": "database unreachable"}, status=500)
    return JsonResponse({"status": "ok"})
