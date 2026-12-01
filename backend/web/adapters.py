"""django-allauth adapters (B3): GitHub is the only way to become a student."""
from allauth.account.adapter import DefaultAccountAdapter
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter

from tracker.models import Student


class NoPasswordSignupAdapter(DefaultAccountAdapter):
    """Close username/password signup. Staff still log in through /admin/."""

    def is_open_for_signup(self, request):
        return False


class GitHubStudentAdapter(DefaultSocialAccountAdapter):
    def is_open_for_signup(self, request, sociallogin):
        return sociallogin.account.provider == "github"

    def save_user(self, request, sociallogin, form=None):
        user = super().save_user(request, sociallogin, form)
        ensure_student(user, sociallogin.account.extra_data.get("login", ""))
        return user

    def pre_social_login(self, request, sociallogin):
        # Returning students: keep the username in step if they renamed on GitHub.
        if sociallogin.is_existing:
            ensure_student(sociallogin.user, sociallogin.account.extra_data.get("login", ""))


def ensure_student(user, github_login: str) -> Student | None:
    """Create or update the Student for a GitHub-authenticated user."""
    if not github_login:
        return None
    student = Student.objects.filter(user=user).first()
    if student is None:
        return Student.objects.create(user=user, github_username=github_login)
    if student.github_username != github_login:
        student.github_username = github_login
        student.save(update_fields=["github_username"])
    return student
