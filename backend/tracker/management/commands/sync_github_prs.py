"""Hourly refresh of each registered repo's recent PRs (B5).
Run by .github/workflows/hackatime-sync.yml after sync_hackatime.

    python manage.py sync_github_prs

A failure for one repo keeps its previous PRs and moves on; the run exits non-zero
so the workflow shows it.
"""
import logging

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from tracker.github_prs import GitHubError, recent_prs
from tracker.models import TrackedRepo

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Fetch each student's recent PRs on their registered repos from GitHub."

    def handle(self, *args, **options):
        repos = (TrackedRepo.objects.select_related("student")
                 .filter(student__consented_at__isnull=False))
        updated = failed = 0
        for repo in repos:
            try:
                prs = recent_prs(repo.full_name, repo.student.github_username)
            except GitHubError as exc:
                failed += 1
                self.stderr.write(f"{repo.full_name} ({repo.student}): {exc}")
                continue
            repo.recent_prs = prs
            repo.prs_checked_at = timezone.now()
            repo.save(update_fields=["recent_prs", "prs_checked_at"])
            updated += 1
        self.stdout.write(f"Done: {updated} repos updated, {failed} failed.")
        if failed:
            raise CommandError(f"{failed} repo(s) failed")
