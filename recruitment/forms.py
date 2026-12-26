"""Validated public filters and administrative PDF uploads."""

from django import forms

from recruitment.models import Notification, Source
from recruitment.validators import MAX_PDF_BYTES, validate_pdf_content


class RecruitmentFilterForm(forms.Form):
    q = forms.CharField(required=False, max_length=200, label="Title or post name")
    source = forms.ModelChoiceField(required=False, queryset=Source.objects.all(), empty_label="All sources")
    status = forms.ChoiceField(
        required=False, choices=[("", "All statuses"), *Notification.Status.choices]
    )
    availability = forms.ChoiceField(
        required=False,
        choices=[
            ("", "All availability"),
            ("open", "Open"),
            ("expired", "Expired"),
            ("closed", "Closed / cancelled"),
            ("unknown", "Deadline not specified"),
            ("unavailable", "Unavailable / error"),
        ],
    )
    deadline_from = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    deadline_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    sort = forms.ChoiceField(
        required=False,
        choices=[
            ("deadline_desc", "Latest deadline"),
            ("deadline", "Nearest deadline"),
            ("published", "Recently published"),
            ("title", "Title A–Z"),
        ],
    )

    def clean(self):
        data = super().clean()
        start, end = data.get("deadline_from"), data.get("deadline_to")
        if start and end and start > end:
            self.add_error("deadline_to", "End date must be on or after start date.")
        return data


class PathwayPreviewForm(forms.Form):
    dob = forms.DateField(label="Sample date of birth", widget=forms.DateInput(attrs={"type": "date"}))
    category = forms.ChoiceField(
        choices=[("general", "General"), ("ews", "EWS"), ("obc", "OBC"), ("sc", "SC"), ("st", "ST")],
    )
    degree = forms.CharField(required=False, max_length=100)
    experience = forms.CharField(required=False, max_length=50, help_text="For example, 5 years 6 months")


class NotificationAdminForm(forms.ModelForm):
    pdf_upload = forms.FileField(
        required=False,
        label="Upload PDF",
        help_text="PDF only, up to 50 MiB. Replaces the stored PDF.",
    )

    class Meta:
        model = Notification
        exclude = ("pdf_path",)

    def clean_pdf_upload(self):
        upload = self.cleaned_data.get("pdf_upload")
        if upload:
            if not upload.name.lower().endswith(".pdf") or upload.size > MAX_PDF_BYTES:
                raise forms.ValidationError("Provide a PDF of at most 50 MiB.")
            validate_pdf_content(upload.read(MAX_PDF_BYTES + 1))
            upload.seek(0)
        return upload
