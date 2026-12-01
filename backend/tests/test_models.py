"""B1: the data model behaves as docs/API.md §6 says."""
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction

from tracker.models import ActivityInterval, Student, TrackedRepo

pytestmark = pytest.mark.django_db
BACKEND = Path(__file__).resolve().parent.parent
T0 = datetime(2026, 12, 2, 10, 0, tzinfo=UTC)


def make_student(username="asha"):
    user = get_user_model().objects.create_user(username=username)
    return Student.objects.create(user=user, github_username=username)


def make_repo(student, full_name="learningequality/kolibri"):
    return TrackedRepo.objects.create(student=student, full_name=full_name,
                                      hackatime_project="kolibri")


def make_interval(student, repo, start=T0, minutes=15, ref="a" * 64, source="codex"):
    return ActivityInterval.objects.create(
        student=student, repo=repo, source=source, kind="human",
        start=start, end=start + timedelta(minutes=minutes), ref=ref)


def test_create_and_read_back():
    student = make_student()
    repo = make_repo(student)
    interval = make_interval(student, repo)
    assert str(student) == "asha"
    assert list(student.repos.all()) == [repo]
    assert interval.received_at is not None


def test_same_interval_key_cannot_be_stored_twice():
    # The ingest endpoint relies on this to be idempotent (API.md §3).
    student = make_student()
    repo = make_repo(student)
    make_interval(student, repo)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_interval(student, repo, minutes=30)   # same student/source/ref/start


def test_same_start_different_source_is_fine():
    student = make_student()
    repo = make_repo(student)
    make_interval(student, repo, source="codex")
    make_interval(student, repo, source="claude_code")
    assert ActivityInterval.objects.count() == 2


@pytest.mark.parametrize("minutes", [0, -5])
def test_empty_or_reversed_interval_rejected_by_database(minutes):
    student = make_student()
    repo = make_repo(student)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_interval(student, repo, minutes=minutes)


def test_repo_registered_once_per_student_but_shared_across_students():
    a, b = make_student("asha"), make_student("bilal")
    make_repo(a)
    make_repo(b)   # two students can work on the same upstream repo
    with pytest.raises(IntegrityError), transaction.atomic():
        make_repo(a)


def test_github_username_is_unique():
    make_student("asha")
    user = get_user_model().objects.create_user(username="asha2")
    with pytest.raises(IntegrityError), transaction.atomic():
        Student.objects.create(user=user, github_username="asha")


def test_interval_repo_must_belong_to_same_student():
    a, b = make_student("asha"), make_student("bilal")
    b_repo = make_repo(b)
    interval = ActivityInterval(student=a, repo=b_repo, source="codex", kind="human",
                                start=T0, end=T0 + timedelta(minutes=5), ref="a" * 64)
    with pytest.raises(ValidationError):
        interval.full_clean()


def test_hackatime_token_encrypted_at_rest():
    student = make_student()
    student.hackatime_access_token = "hk_live_secret_token"
    student.save()
    with connection.cursor() as cursor:
        cursor.execute("SELECT hackatime_access_token FROM tracker_student WHERE id = %s",
                       [student.id])
        raw = cursor.fetchone()[0]
    assert "hk_live_secret_token" not in raw          # not stored in plain text
    assert Student.objects.get(id=student.id).hackatime_access_token == "hk_live_secret_token"
    assert Student.objects.get(id=student.id).hackatime_connected


def test_deleting_the_user_deletes_all_their_data():
    # "Delete my data" (M2) deletes the user; everything else must go with it.
    student = make_student()
    repo = make_repo(student)
    make_interval(student, repo)
    student.user.delete()
    assert not Student.objects.exists()
    assert not TrackedRepo.objects.exists()
    assert not ActivityInterval.objects.exists()


def test_students_listed_alphabetically():
    for name in ["zara", "asha", "mira"]:
        make_student(name)
    assert [s.github_username for s in Student.objects.all()] == ["asha", "mira", "zara"]


def test_production_refuses_to_start_without_encryption_salt():
    env = {k: v for k, v in os.environ.items()
           if k not in ("DJANGO_DEBUG", "DJANGO_FIELD_ENCRYPTION_SALT")}
    env.update(PYTHONPATH=str(BACKEND), DJANGO_SECRET_KEY="probe-key")
    probe = (
        "import dotenv; dotenv.load_dotenv = lambda *a, **k: False\n"
        "try:\n"
        "    import config.settings\n"
        "except Exception as e:\n"
        "    print(type(e).__name__, e)\n"
    )
    result = subprocess.run([sys.executable, "-c", probe], env=env, cwd=BACKEND,
                            capture_output=True, text=True, check=True)
    assert result.stdout.startswith("ImproperlyConfigured")
    assert "DJANGO_FIELD_ENCRYPTION_SALT" in result.stdout


@pytest.mark.parametrize("model", ["student", "trackedrepo", "activityinterval"])
def test_admin_pages_load(admin_client, model):
    student = make_student()
    student.hackatime_access_token = "hk_live_secret_token"
    student.save()
    repo = make_repo(student)
    make_interval(student, repo)
    obj_id = {"student": student.id, "trackedrepo": repo.id,
              "activityinterval": ActivityInterval.objects.get().id}[model]
    changelist = admin_client.get(f"/admin/tracker/{model}/")
    detail = admin_client.get(f"/admin/tracker/{model}/{obj_id}/change/")
    assert changelist.status_code == 200
    assert detail.status_code == 200
    # The token must never be rendered in admin, encrypted or not.
    assert b"hk_live_secret_token" not in changelist.content + detail.content
