from django.http import JsonResponse


def healthz(request):
    """Liveness check for the host and for `curl` against staging. Reveals nothing."""
    return JsonResponse({"status": "ok"})
