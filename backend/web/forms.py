import re

from django import forms

from tracker.models import TrackedRepo

# GitHub owner: letters, digits, single hyphens; repo: letters, digits, . _ -
REPO_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}/[A-Za-z0-9._-]{1,100}$")


class RepoForm(forms.Form):
    full_name = forms.CharField(
        label="Upstream repository", max_length=140,
        help_text="The organisation's repo, not your fork. Forks are matched automatically.",
        widget=forms.TextInput(attrs={"placeholder": "learningequality/kolibri",
                                      "autocomplete": "off", "spellcheck": "false"}))
    hackatime_project = forms.CharField(
        label="Hackatime project", max_length=140, required=False,
        help_text="Usually the folder name. Leave blank to use the repo name.",
        widget=forms.TextInput(attrs={"placeholder": "kolibri", "autocomplete": "off",
                                      "spellcheck": "false"}))

    def __init__(self, student, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.student = student

    def clean_full_name(self):
        value = self.cleaned_data["full_name"].strip()
        value = re.sub(r"^(https?://)?(www\.)?github\.com/", "", value).removesuffix(".git").strip("/")
        if not REPO_RE.match(value):
            raise forms.ValidationError("Use the form owner/name, e.g. learningequality/kolibri.")
        if self.student.repos.filter(full_name__iexact=value).exists():
            raise forms.ValidationError("You've already registered this repo.")
        return value

    def save(self) -> TrackedRepo:
        full_name = self.cleaned_data["full_name"]
        project = self.cleaned_data["hackatime_project"].strip() or full_name.split("/")[1]
        return TrackedRepo.objects.create(student=self.student, full_name=full_name,
                                          hackatime_project=project)
