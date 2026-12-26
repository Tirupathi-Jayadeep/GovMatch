from django import forms

from accounts.models import Profile
from eligibility.models import EligibilityResult
from recruitment.models import Source
from recruitment.models import Notification
from eligibility.forms import EvaluationForm
from recruitment.deadlines import ist_now


class TrackingForm(forms.Form):
    status = forms.ChoiceField(choices=EligibilityResult.ResultStatus.choices)
    application_ref = forms.CharField(required=False, max_length=100, label="Application reference")
    application_notes = forms.CharField(
        required=False, max_length=5000, widget=forms.Textarea(attrs={"rows": 3}), label="Notes"
    )


class RecheckForm(EvaluationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields["notification_id"]
        field.queryset = field.queryset.exclude(published_on__gt=ist_now().date())

    notification_id = forms.ModelChoiceField(
        queryset=Notification.objects.filter(review_state="approved", is_current=True),
        required=False,
        label="Notification (optional)",
    )


class StartTrackingForm(TrackingForm):
    profile = forms.ModelChoiceField(queryset=Profile.objects.none())

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["profile"].queryset = Profile.objects.filter(user=user).order_by(
            "-is_active", "pk"
        )


class DashboardFilterForm(forms.Form):
    profile = forms.ModelChoiceField(queryset=Profile.objects.none(), required=False)
    search = forms.CharField(required=False, max_length=200)
    verdict_filter = forms.ChoiceField(
        required=False, choices=[("all", "All verdicts"), *EligibilityResult.Verdict.choices]
    )
    status_filter = forms.ChoiceField(
        required=False,
        choices=[("all", "All tracking states"), *EligibilityResult.ResultStatus.choices],
    )
    source_filter = forms.ModelChoiceField(queryset=Source.objects.none(), required=False)
    deadline_filter = forms.ChoiceField(
        required=False,
        choices=[
            ("all", "Any deadline"),
            ("closing_soon", "Within 7 days"),
            ("this_month", "Within 30 days"),
            ("active", "Active / date unknown"),
            ("expired", "Expired"),
            ("unknown", "Date unknown"),
            ("closed", "Closed / superseded"),
        ],
    )
    sort_by = forms.ChoiceField(
        required=False,
        choices=[
            ("deadline_asc", "Deadline first"),
            ("deadline_desc", "Deadline last"),
            ("post_name", "Post name"),
            ("verdict", "Verdict"),
            ("applied_desc", "Recently applied"),
            ("recent", "Recently evaluated"),
        ],
    )
    group_by = forms.ChoiceField(
        required=False,
        choices=[
            ("none", "No groups"),
            ("education", "Education"),
            ("sector", "Sector"),
        ],
    )
    education_filter = forms.ChoiceField(
        required=False,
        choices=[
            ("all", "Any education"),
            ("10th", "10th Pass"),
            ("12th", "12th Pass"),
            ("ug", "Undergraduate (UG)"),
            ("pg", "Postgraduate (PG)"),
        ],
    )
    sector_filter = forms.ChoiceField(
        required=False,
        choices=[
            ("all", "Any sector"),
            ("Railways", "Railways"),
            ("Banking & Finance", "Banking & Finance"),
            ("Staff Selection (SSC)", "Staff Selection (SSC)"),
            ("State PSC", "State PSC"),
            ("Civil Services (UPSC)", "Civil Services (UPSC)"),
            ("Other Commissions", "Other Commissions"),
        ],
    )
    job_type_filter = forms.ChoiceField(
        required=False,
        choices=[
            ("all", "Any job type"),
            ("Officer / Executive", "Officer / Executive"),
            ("Clerk / Assistant", "Clerk / Assistant"),
            ("Technical / Specialist", "Technical / Specialist"),
            ("General / Other", "General / Other"),
        ],
    )
    location_filter = forms.CharField(required=False, max_length=80)

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["profile"].queryset = Profile.objects.filter(user=user).order_by(
            "-is_active", "pk"
        )
        self.fields["source_filter"].queryset = (
            Source.objects.filter(
                notifications__posts__eligibility_results__profile__user=user,
                notifications__review_state="approved",
            )
            .distinct()
            .order_by("name", "pk")
        )
