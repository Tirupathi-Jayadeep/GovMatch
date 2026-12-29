"""Candidate profile selection scoped to the authenticated owner."""

from django import forms

from accounts.models import Profile


class EvaluationForm(forms.Form):
    profile = forms.ModelChoiceField(queryset=Profile.objects.none(), label="Candidate profile")

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["profile"].queryset = Profile.objects.filter(user=user).order_by(
            "-is_active", "pk"
        )


class DiscoveryForm(EvaluationForm):
    q = forms.CharField(required=False, max_length=100, label="Search jobs",
                        widget=forms.TextInput(attrs={"type": "search", "placeholder": "Job title, department or degree"}))
    deadline = forms.ChoiceField(required=False, label="Closing date", choices=[
        ("", "Any deadline"), ("0", "Today"), ("7", "Next 7 days"),
        ("30", "Next 30 days"), ("unknown", "Date not specified"),
    ])
    sort = forms.ChoiceField(required=False, label="Sort by", choices=[
        ("", "Best match"), ("deadline", "Closing soonest"), ("newest", "Recently published"),
    ])
    verdict = forms.ChoiceField(required=False, choices=[
        ("", "All jobs"), ("eligible", "Eligible"), ("check", "Needs verification"),
        ("not_eligible", "Not eligible"),
    ])
    tracking = forms.ChoiceField(required=False, label="Tracking", choices=[
        ("", "Any status"), ("new", "Not yet tracked"), ("saved", "Saved"), ("applied", "Applied"),
    ])

    def __init__(self, *args, **kwargs):
        from django.conf import settings
        from recruitment.scope import CATEGORIES

        super().__init__(*args, **kwargs)
        if settings.RECRUITMENT_SCOPE == "core":
            self.fields["category"] = forms.ChoiceField(
                required=False, label="Recruitment category",
                choices=[("", "All five categories"), *((name, name) for name in CATEGORIES)],
            )

    service_only = forms.BooleanField(
        required=False,
        label="My work history meets at least one route’s duration",
        help_text="Includes only posts with comparable work requirements. Other qualifications still apply.",
    )
