from django.contrib import admin
from django.utils.html import format_html

from .models import (ActivityInterval, Document, HelpRequest, Mentor, Milestone, PullRequest,
                     Season, Student, TrackedRepo, WeeklyNote)


class TrackedRepoInline(admin.TabularInline):
    model = TrackedRepo
    extra = 1


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ["github_username", "user", "consented_at", "hackatime_connected",
                    "hackatime_last_synced"]
    search_fields = ["github_username", "user__username", "user__email"]
    # The Hackatime token never appears in admin, not even encrypted: it's a
    # credential for the student's account. Connecting happens on the settings page (B4).
    exclude = ["hackatime_access_token"]
    readonly_fields = ["hackatime_last_synced"]
    inlines = [TrackedRepoInline]

    @admin.display(boolean=True, description="Hackatime")
    def hackatime_connected(self, obj):
        return obj.hackatime_connected


@admin.register(TrackedRepo)
class TrackedRepoAdmin(admin.ModelAdmin):
    list_display = ["full_name", "student", "hackatime_project"]
    search_fields = ["full_name", "student__github_username", "hackatime_project"]
    list_select_related = ["student"]


@admin.register(ActivityInterval)
class ActivityIntervalAdmin(admin.ModelAdmin):
    list_display = ["student", "repo", "source", "kind", "start", "end", "minutes", "received_at"]
    list_filter = ["source", "kind", "start"]
    search_fields = ["student__github_username", "repo__full_name"]
    date_hierarchy = "start"
    list_select_related = ["student", "repo"]

    # Intervals only come from clients (ingest) and the Hackatime sync, so admin can
    # look and delete but not add or edit — hand-made rows would be untraceable.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description="Min")
    def minutes(self, obj):
        return round((obj.end - obj.start).total_seconds() / 60, 1)


class MilestoneInline(admin.TabularInline):
    model = Milestone
    extra = 3


@admin.register(Season)
class SeasonAdmin(admin.ModelAdmin):
    """Staff set the season up here: its dates, then milestones (bonding, midterm, final)."""
    list_display = ["name", "starts_on", "ends_on"]
    inlines = [MilestoneInline]


@admin.register(PullRequest)
class PullRequestAdmin(admin.ModelAdmin):
    """Read-only: PRs come from GitHub via the hourly sync, never by hand."""
    list_display = ["repo", "number", "title", "state", "created_at", "merged_at"]
    list_filter = ["state"]
    search_fields = ["title", "repo__full_name", "repo__student__github_username"]
    list_select_related = ["repo"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    """Read-only: students add and remove their own documentation links on the member page."""
    list_display = ["title", "student", "pull_request", "added_at", "link"]
    search_fields = ["title", "student__github_username"]
    list_select_related = ["student", "pull_request__repo"]

    @admin.display(description="Google Doc")
    def link(self, obj):
        return format_html('<a href="{}" target="_blank" rel="noopener noreferrer">Open</a>', obj.url)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(WeeklyNote)
class WeeklyNoteAdmin(admin.ModelAdmin):
    """Read-only: students write their own weekly notes on the member page."""
    list_display = ["student", "week_of", "updated_at"]
    search_fields = ["student__github_username"]
    list_select_related = ["student"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(HelpRequest)
class HelpRequestAdmin(admin.ModelAdmin):
    """Read-only: students ask on their member page; mentors answer from the student's file."""
    list_display = ["student", "created_at", "handled_at"]
    list_filter = [("handled_at", admin.EmptyFieldListFilter)]
    search_fields = ["student__github_username"]
    list_select_related = ["student"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Mentor)
class MentorAdmin(admin.ModelAdmin):
    """A1/A3: who may open the mentor area, and which members they look after. Faculty with a
    staff account are mentors already and need no row here."""
    list_display = ["github_username", "student_count", "added_at"]
    search_fields = ["github_username"]
    filter_horizontal = ["students"]

    @admin.display(description="Students")
    def student_count(self, obj):
        return obj.students.count() or "everyone"
