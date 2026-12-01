"""Sign-in and onboarding (B3), privacy & consent, ingest token, "Delete my data" (M2).

Flow: sign in with GitHub → privacy page → tick "I understand" → register repo →
token page. `start` sends you to whichever step is next. The token page is
unreachable until the student has consented, and ingest refuses data from anyone
who hasn't (api/views.py), so consent can't be skipped by any route.
"""
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST
from rest_framework.authtoken.models import Token

from tracker.models import Student, TrackedRepo

from .forms import RepoForm


def _student(request) -> Student | None:
    if not request.user.is_authenticated:
        return None
    return Student.objects.filter(user=request.user).first()


@require_http_methods(["GET", "POST"])
def privacy(request):
    """Public: anyone can read what we collect before signing up. Logged-in
    students who haven't consented also get the consent form here."""
    student = _student(request)
    if request.method == "POST":
        if student is None:
            return redirect("web:privacy")
        if request.POST.get("understand") != "yes":
            messages.error(request, "Tick the box to confirm you've read this page.")
            return redirect("web:privacy")
        if student.consented_at is None:
            student.consented_at = timezone.now()
            student.save(update_fields=["consented_at"])
        return redirect("web:start")
    return render(request, "web/privacy.html", {"student": student})


@login_required
@require_http_methods(["GET"])
def token(request):
    student = _student(request)
    if student is None:
        return render(request, "web/no_profile.html", status=403)
    if student.consented_at is None:
        messages.info(request, "Please read and accept the privacy page first.")
        return redirect("web:privacy")
    ingest_token, _ = Token.objects.get_or_create(user=request.user)
    return render(request, "web/token.html", {"student": student, "token": ingest_token.key})


@login_required
@require_POST
def regenerate_token(request):
    student = _student(request)
    if student is None or student.consented_at is None:
        return redirect("web:privacy")
    # Deleting the old token disconnects every client that used it.
    Token.objects.filter(user=request.user).delete()
    Token.objects.create(user=request.user)
    messages.success(request, "New token created. Paste it into the extension and the "
                              "companion — the old one no longer works.")
    return redirect("web:token")


@login_required
@require_http_methods(["GET", "POST"])
def delete_my_data(request):
    student = _student(request)
    if request.method == "POST":
        expected = student.github_username if student else request.user.get_username()
        if request.POST.get("confirm", "").strip() != expected:
            messages.error(request, f'Type "{expected}" exactly to confirm.')
            return redirect("web:delete")
        user = request.user
        logout(request)
        # Cascades to Student, TrackedRepo, ActivityInterval, the ingest token and the
        # stored Hackatime token (tests/test_web.py checks each).
        user.delete()
        messages.success(request, "Your account and all your data have been deleted.")
        return redirect("web:privacy")
    return render(request, "web/delete.html", {"student": student})


def sign_in(request):
    if request.user.is_authenticated:
        return redirect("web:start")
    return render(request, "web/sign_in.html")


@login_required
def start(request):
    """Send a signed-in user to their next onboarding step."""
    student = _student(request)
    if student is None:
        return render(request, "web/no_profile.html", status=403)
    if student.consented_at is None:
        return redirect("web:privacy")
    if not student.repos.exists():
        return redirect("web:repos")
    return redirect("web:token")


@login_required
@require_http_methods(["GET", "POST"])
def repos(request):
    student = _student(request)
    if student is None:
        return render(request, "web/no_profile.html", status=403)
    if student.consented_at is None:
        return redirect("web:privacy")
    form = RepoForm(student, request.POST or None)
    if request.method == "POST" and form.is_valid():
        repo = form.save()
        messages.success(request, f"Registered {repo.full_name}.")
        return redirect("web:start" if student.repos.count() == 1 else "web:repos")
    return render(request, "web/repos.html", {"student": student, "form": form,
                                              "repos": student.repos.all()})


@login_required
@require_POST
def remove_repo(request, repo_id):
    student = _student(request)
    repo = TrackedRepo.objects.filter(id=repo_id, student=student).first()
    if repo:
        repo.delete()   # cascades to its intervals
        messages.success(request, f"Removed {repo.full_name} and its intervals.")
    return redirect("web:repos")
