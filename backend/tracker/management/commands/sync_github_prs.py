"""Hourly refresh of each registered repo's PRs (B5, Season view).
Run by .github/workflows/hackatime-sync.yml after sync_hackatime.

    python manage.py sync_github_prs

PRs are upserted by (repo, number): new ones are added, known ones get their latest
title and state. A failure for one repo keeps its previous PRs and moves on; the run exits non-zero
so the workflow shows it.
"""
import logging

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from tracker.github_prs import GitHubError, recent_prs
from tracker.models import PullRequest, TrackedRepo

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Fetch each student's PRs on their registered repos from GitHub."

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
            with transaction.atomic():
                for pr in prs:
                    PullRequest.objects.update_or_create(
                        repo=repo, number=pr["number"],
                        defaults={k: pr[k] for k in ("title", "url", "state",
                                                     "created_at", "merged_at")})
                repo.prs_checked_at = timezone.now()
                repo.save(update_fields=["prs_checked_at"])
            updated += 1
        self.stdout.write(f"Done: {updated} repos updated, {failed} failed.")
        if failed:
            raise CommandError(f"{failed} repo(s) failed")
