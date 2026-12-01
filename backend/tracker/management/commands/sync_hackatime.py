"""Hourly Hackatime pull (B4). Run by .github/workflows/hackatime-sync.yml.

    python manage.py sync_hackatime            # every connected student
    python manage.py sync_hackatime asha       # one student, by GitHub username

One student's failure never stops the others. The command exits non-zero if any
student failed for a reason other than a revoked token, so the workflow run goes
red and someone notices an outage or an API change.
"""
from django.core.management.base import BaseCommand, CommandError

from tracker.hackatime import HackatimeError
from tracker.hackatime_sync import sync_student
from tracker.models import Student


class Command(BaseCommand):
    help = "Pull Hackatime heartbeats for connected students and store them as intervals."

    def add_arguments(self, parser):
        parser.add_argument("usernames", nargs="*", help="GitHub usernames (default: everyone)")

    def handle(self, *args, usernames, **options):
        students = (Student.objects.exclude(hackatime_access_token=None)
                    .filter(consented_at__isnull=False).prefetch_related("repos"))
        if usernames:
            students = students.filter(github_username__in=usernames)

        synced = failed = disconnected = 0
        for student in students:
            try:
                result = sync_student(student)
            except HackatimeError as exc:
                failed += 1
                # The message names the endpoint and status only; never the token.
                self.stderr.write(f"{student.github_username}: {exc}")
                continue
            if result.disconnected:
                disconnected += 1
                self.stdout.write(f"{student.github_username}: token rejected, disconnected")
            else:
                synced += 1
                self.stdout.write(f"{student.github_username}: {result.days} days, "
                                  f"{result.intervals} intervals")

        self.stdout.write(f"Done: {synced} synced, {disconnected} disconnected, {failed} failed.")
        if failed:
            raise CommandError(f"{failed} student(s) failed to sync")
