"""A1–A3: the mentor role, the mentor-only area and each mentor's students."""
from datetime import UTC, datetime

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from tracker.models import Mentor, Student
from web import roles

pytestmark = pytest.mark.django_db
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
MENTOR = "/dashboard/mentor/"


def person(name, consented=True, staff=False):
    """Everyone who signs in with GitHub gets a Student row (web/adapters.py)."""
    user = get_user_model().objects.create_user(username=name, is_staff=staff)
    return Student.objects.create(user=user, github_username=name,
                                  consented_at=NOW if consented else None)


def test_admin_marks_a_github_account_as_mentor_case_insensitively(client):
    senior = person("Senior", consented=False)
    assert not roles.is_mentor(senior.user)
    Mentor.objects.create(github_username="senior")
    fresh = get_user_model().objects.get(pk=senior.user_id)   # a new request, no cache
    assert roles.is_mentor(fresh)
    client.force_login(senior.user)
    assert client.get(MENTOR).status_code == 200          # no student consent needed
    assert client.get("/dashboard/").status_code == 200    # nor for the named table
    assert client.get("/dashboard/start/").url == MENTOR


def test_duplicate_mentor_is_refused_whatever_the_case():
    Mentor.objects.create(github_username="octocat")
    with pytest.raises(ValidationError):
        Mentor(github_username="@OctoCat").full_clean()


def test_staff_are_mentors_without_a_row(client):
    client.force_login(get_user_model().objects.create_user(username="faculty", is_staff=True))
    assert client.get(MENTOR).status_code == 200


def test_students_get_403_on_every_mentor_page(client):
    client.force_login(person("asha").user)
    assert client.get(MENTOR).status_code == 403
    assert client.get(MENTOR + "?all=1").status_code == 403


def test_nav_shows_mentor_only_to_mentors(client):
    client.force_login(person("asha").user)
    html = client.get("/dashboard/").content.decode()
    assert MENTOR not in html and "This week" not in html
    client.force_login(get_user_model().objects.create_user(username="faculty", is_staff=True))
    html = client.get("/dashboard/").content.decode()
    assert f'<a href="{MENTOR}">Mentor</a>' in html


def test_my_students_by_default_with_a_switch_to_everyone(client):
    asha = person("asha")
    person("bilal")
    mentor = person("senior")
    Mentor.objects.create(github_username="senior").students.add(asha)
    client.force_login(mentor.user)
    html = client.get(MENTOR).content.decode()
    assert ">asha<" in html and ">bilal<" not in html and "My students" in html
    html = client.get(MENTOR + "?all=1").content.decode()
    assert ">asha<" in html and ">bilal<" in html


def test_mentor_with_nobody_linked_sees_everyone_and_no_switch(client):
    person("asha")
    person("bilal")
    Mentor.objects.create(github_username="teacher")
    client.force_login(person("teacher", consented=False).user)
    html = client.get(MENTOR).content.decode()
    assert ">asha<" in html and ">bilal<" in html and "My students" not in html


def test_deleting_a_student_unlinks_them():
    asha = person("asha")
    mentor = Mentor.objects.create(github_username="senior")
    mentor.students.add(asha)
    asha.user.delete()
    assert mentor.students.count() == 0


# --- "My page": where a student writes (notes, documentation, blockers) -------------------------

def test_nav_has_my_page_for_a_set_up_student(client):
    asha = person("asha")
    client.force_login(asha.user)
    html = client.get("/dashboard/").content.decode()
    assert '<a href="/dashboard/students/asha/">My page</a>' in html
    own = client.get("/dashboard/students/asha/").content.decode()
    assert '<a href="/dashboard/students/asha/" aria-current="page">My page</a>' in own
    assert 'aria-current="page">Members</a>' not in own                  # not both highlighted
    person("bilal")
    other = client.get("/dashboard/students/bilal/").content.decode()
    assert 'aria-current="page">Members</a>' in other


def test_no_my_page_before_consent_or_for_staff_without_a_profile(client):
    client.force_login(person("ghost", consented=False).user)
    assert "My page" not in client.get("/dashboard/privacy/").content.decode()
    client.force_login(get_user_model().objects.create_user(username="faculty", is_staff=True))
    assert "My page" not in client.get("/dashboard/").content.decode()


def test_members_table_marks_your_own_row(client):
    person("asha")
    person("bilal")
    client.force_login(Student.objects.get(github_username="asha").user)
    html = client.get("/dashboard/").content.decode()
    assert '>asha</a><span class="you-tag">You</span></span>' in html
    assert html.count('class="you-tag"') == 1
