"""AI summaries of linked documentation (D2, #40). Run by .github/workflows/summaries.yml
every 15 minutes; safe to run by hand: `python manage.py summarise_documents`."""
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from web import summaries


class Command(BaseCommand):
    help = "Summarise new or changed documentation links with the AI provider."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=summaries.PER_RUN,
                            help="documents to look at in this run (default %(default)s)")

    def handle(self, *args, limit, **options):
        ai = summaries.provider()
        if ai is None:
            self.stdout.write("GROQ_API_KEY isn't set: no summaries (see backend/DEPLOY.md).")
            return
        counts = summaries.run(timezone.now(), ai, limit=limit)
        self.stdout.write(", ".join(f"{n} {what}" for what, n in sorted(counts.items()))
                          or "Nothing to do.")
        if counts["failed"]:
            # Rate limits and Google hiccups aren't failures; a provider error is.
            raise CommandError(f"{counts['failed']} summary request(s) failed; see the log above.")
