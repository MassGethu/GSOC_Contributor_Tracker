"""Sign-in and onboarding (B3), privacy & consent, ingest token, "Delete my data" (M2),
Hackatime connect (B4).

Flow: sign in with GitHub → privacy page → tick "I understand" → register repo →
token page. `start` sends you to whichever step is next. The token page is
unreachable until the student has consented, and ingest refuses data from anyone
who hasn't (api/views.py), so consent can't be skipped by any route.
"""
import secrets
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST
from rest_framework.authtoken.models import Token

from tracker import hackatime
from tracker.hackatime_sync import sync_student
from tracker.models import ActivityInterval, PullRequest, Student, TrackedRepo

from . import dashboard, journey, periods
from . import season as seasons
from . import lifetime
from .forms import RepoForm
from .notes import note_context
from . import roles
from .roles import is_mentor
from .setup import check as setup_check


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
    return render(request, "web/token.html", {
        "student": student, "token": ingest_token.key,
        "clients": setup_check(student, timezone.now()),
    })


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
        if student and student.hackatime_access_token:
            hackatime.revoke(student.hackatime_access_token)   # best effort
        logout(request)
        # Cascades to Student, TrackedRepo, ActivityInterval, Document links, weekly notes, help requests,
        # private mentor notes about them (D1), the mentor links (A3), the ingest token
        # and the stored Hackatime token (tests/test_web.py checks each).
        user.delete()
        messages.success(request, "Your account and all your data have been deleted.")
        return redirect("web:privacy")
    counts = None
    if student is not None:
        counts = {"intervals": ActivityInterval.objects.filter(student=student).count(),
                  "repos": student.repos.count(),
                  "documents": student.documents.count(),
                  "notes": student.notes.count(),
                  "help": student.help_requests.count(),
                  "hackatime": student.hackatime_connected}
    return render(request, "web/delete.html", {"student": student, "counts": counts})


def sign_in(request):
    if request.user.is_authenticated:
        return redirect("web:start")
    return render(request, "web/sign_in.html")


@login_required
def start(request):
    """Send a signed-in user to their next onboarding step, or home once they're set up
    (anything uploaded yet): their own page, where they write weekly notes and add
    documentation. Mentors who aren't also set-up students go to the mentor area."""
    student = _student(request)
    if is_mentor(request.user) and (student is None or student.consented_at is None):
        return redirect("web:mentor")
    if student is None:
        return render(request, "web/no_profile.html", status=403)
    if student.consented_at is None:
        return redirect("web:privacy")
    if not student.repos.exists():
        return redirect("web:repos")
    if not ActivityInterval.objects.filter(student=student).exists():
        return redirect("web:token")
    return redirect("web:member", student.github_username)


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


# --- Hackatime (B4) ------------------------------------------------------------------------
# OAuth authorization code flow with PKCE and a `state` check. The verifier and state
# live in the session between "Connect" and the callback, and are used once.

OAUTH_SESSION_KEY = "hackatime_oauth"


def _consented_student(request) -> Student | None:
    student = _student(request)
    return student if student and student.consented_at else None


def _callback_url(request) -> str:
    return request.build_absolute_uri(reverse("web:hackatime-callback"))


@login_required
@require_http_methods(["GET"])
def hackatime_settings(request):
    student = _student(request)
    if student is None:
        return render(request, "web/no_profile.html", status=403)
    if student.consented_at is None:
        return redirect("web:privacy")
    return render(request, "web/hackatime.html", {
        "student": student, "repos": student.repos.all(),
        "configured": hackatime.is_configured()})


@login_required
@require_POST
def hackatime_connect(request):
    student = _consented_student(request)
    if student is None:
        return redirect("web:privacy")
    if not hackatime.is_configured():
        messages.error(request, "Hackatime isn't set up on this server yet.")
        return redirect("web:hackatime")
    state = secrets.token_urlsafe(32)
    verifier, challenge = hackatime.new_pkce_pair()
    request.session[OAUTH_SESSION_KEY] = {"state": state, "verifier": verifier}
    return redirect(hackatime.authorize_url(_callback_url(request), state, challenge))


@login_required
@require_http_methods(["GET"])
def hackatime_callback(request):
    student = _consented_student(request)
    if student is None:
        return redirect("web:privacy")
    pending = request.session.pop(OAUTH_SESSION_KEY, None)   # one use only
    if request.GET.get("error"):
        messages.info(request, "Hackatime wasn't connected.")
        return redirect("web:hackatime")
    state, code = request.GET.get("state", ""), request.GET.get("code", "")
    if not pending or not code or not secrets.compare_digest(state, pending["state"]):
        messages.error(request, "That Hackatime sign-in expired or didn't match. Try again.")
        return redirect("web:hackatime")
    try:
        token = hackatime.exchange_code(code, _callback_url(request), pending["verifier"])
    except hackatime.HackatimeError:
        messages.error(request, "Hackatime didn't accept the connection. Try again in a minute.")
        return redirect("web:hackatime")

    old_token = student.hackatime_access_token
    student.hackatime_access_token = token
    student.hackatime_last_synced = None        # backfill the last 7 days on first sync
    student.save(update_fields=["hackatime_access_token", "hackatime_last_synced"])
    if old_token and old_token != token:
        hackatime.revoke(old_token)

    # First pull right away so the student sees it worked; the hourly job retries if not.
    try:
        result = sync_student(student)
    except hackatime.HackatimeError:
        messages.success(request, "Hackatime connected. Your editor time will appear "
                                  "within the hour.")
    else:
        if result.disconnected:
            messages.error(request, "Hackatime rejected the new connection. Try again.")
        elif result.days == 0:
            messages.success(request, "Hackatime connected. Register your GSoC repo so we "
                                      "know which project to pull.")
        else:
            messages.success(request, "Hackatime connected and your last 7 days are synced.")
    return redirect("web:hackatime")


@login_required
@require_POST
def hackatime_disconnect(request):
    student = _student(request)
    if student and student.hackatime_access_token:
        hackatime.revoke(student.hackatime_access_token)
        student.hackatime_access_token = None
        student.save(update_fields=["hackatime_access_token"])
        messages.success(request, "Hackatime disconnected. Time already synced stays; "
                                  "nothing new will be pulled.")
    return redirect("web:hackatime")


# --- Members dashboard (B5) -------------------------------------------------------------------
# Who may look (master context §12, Q2 decided 2 Dec: stays open to students): any signed-in
# member who accepted the privacy page, plus mentors (web/roles.py: staff and Mentor rows).

def _can_view(request):
    """None if the viewer may see the dashboard, else the response to send instead."""
    if is_mentor(request.user):
        return None
    student = _student(request)
    if student is None:
        return render(request, "web/no_profile.html", status=403)
    if student.consented_at is None:
        return redirect("web:privacy")
    return None


@login_required
@require_http_methods(["GET"])
def members(request):
    if (denied := _can_view(request)) is not None:
        return denied
    rows, dates, scale = dashboard.members(timezone.now())
    active = [row for row in rows if row.active_days]
    return render(request, "web/members.html", {
        "rows": rows, "dates": dates, "scale": scale,
        "active_count": len(active),
        "community_total": dashboard.union_total(rows),
        "group_labels": dashboard.GROUP_LABELS,
    })


@login_required
@require_http_methods(["GET"])
def member(request, username):
    if (denied := _can_view(request)) is not None:
        return denied
    student = (Student.objects.filter(github_username__iexact=username, consented_at__isnull=False)
               .prefetch_related("repos__pull_requests").first())
    if student is None:
        raise Http404("No such member")
    now = timezone.now()
    period = periods.parse(request.GET, now)
    row, dates = dashboard.member(student, now, period)
    top, gridlines = dashboard.chart_scale(max((day.total for day in row.days), default=None))
    context = {
        "row": row, "dates": dates, "scale": top, "gridlines": gridlines, "period": period,
        "group_labels": dashboard.GROUP_LABELS,
        "is_me": student.user_id == request.user.id,
    }
    context.update(note_context(student, now, context["is_me"]))
    context.update(_documentation(student, context["is_me"]))
    season = seasons.chosen(request.GET.get("season"), now)
    context.update(journey.context(student, now, seasons.current(now)))
    if season is not None:
        frame, srow = seasons.member(season, student, now)
        week_top, week_grid = seasons.week_scale(srow.peak_week)
        context.update(season=frame, srow=srow, week_scale=week_top, week_grid=week_grid)
    context["lifetime"] = lifetime.member(student, now)
    return render(request, "web/member.html", context)


def _documentation(student: Student, is_me: bool) -> dict:
    """The member page's Documentation card (D1): their Google Doc links, which PRs have one,
    and, on your own page, the PRs you can attach a new link to."""
    docs = list(student.documents.select_related("pull_request__repo"))
    context = {"documents": docs,
               "documented": {d.pull_request_id for d in docs if d.pull_request_id}}
    if is_me:
        context["my_prs"] = list(PullRequest.objects.filter(repo__student=student)
                                 .select_related("repo"))
    return context


@login_required
@require_http_methods(["GET"])
def season(request):
    """The whole GSoC season: the season track, then every member week by week."""
    if (denied := _can_view(request)) is not None:
        return denied
    now = timezone.now()
    choices = seasons.every()
    if request.GET.get("season") == "all":
        rows = lifetime.members(now)
        return render(request, "web/all_time.html", {
            "rows": rows, "choices": choices, "picked": "all",
            "total": sum((r.total for r in rows), timedelta()),
            "opened": sum(r.opened for r in rows), "merged": sum(r.merged for r in rows),
            "group_labels": dashboard.GROUP_LABELS,
        })
    current = seasons.chosen(request.GET.get("season"), now)
    if current is None:
        return render(request, "web/season.html", {"season": None, "choices": choices})
    # B3: mentors get the A3 "My students / Everyone" switch here too; students see everyone.
    ids, show_all, has_mine = roles.scope(request) if is_mentor(request.user) else (None, True, False)
    frame, rows = seasons.members(current, now, ids)
    return render(request, "web/season.html", {
        "season": frame, "rows": rows, "choices": choices, "picked": current.pk,
        "show_all": show_all, "has_mine": has_mine,
        "total": sum((r.total for r in rows), timedelta()),
        "merged": sum(r.merged for r in rows),
        "group_labels": dashboard.GROUP_LABELS,
    })
