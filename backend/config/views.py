from django.http import JsonResponse


def healthz(request):
    """Liveness check for the host and for `curl` against staging. Reveals nothing.

    Also fails (500) if the shared core/ package wasn't deployed with the app — on
    Vercel it is copied in at build time (vercel_build.py), so this catches a broken
    build right away instead of on the first ingest.
    """
    try:
        import core.intervals  # noqa: F401
    except ImportError:
        return JsonResponse({"status": "error", "detail": "core missing"}, status=500)
    return JsonResponse({"status": "ok"})
