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
        label="Only show jobs where my dated work covers the duration for at least one route",
        help_text="Includes only posts with comparable work requirements. Other qualifications still apply.",
    )
