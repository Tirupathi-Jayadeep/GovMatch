"""Django Forms for GovMatch authentication, candidate profile, and settings."""

from datetime import date

from django import forms
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.utils import timezone

from accounts.models import Profile
from eligibility.experience import AREAS, MAX_PERIODS


class ServicePeriodForm(forms.Form):
    start = forms.DateField(label="First day", widget=forms.DateInput(attrs={"type": "date"}))
    end = forms.DateField(
        label="Last day", widget=forms.DateInput(attrs={"type": "date"}),
        required=False, help_text="Leave blank for current work.",
    )
    kind = forms.ChoiceField(
        label="Work type", choices=[("", "Select type"), ("professional", "Professional work"),
                                   ("internship", "Internship")],
    )
    area = forms.ChoiceField(label="Duties", choices=[("", "Select duties"), *AREAS.items()])

    def clean(self):
        values = super().clean()
        start, end = values.get("start"), values.get("end")
        if start and end and end < start:
            self.add_error("end", "Last day cannot precede first day.")
        if any(value and value > timezone.localdate() for value in (start, end)):
            raise ValidationError("Enter work already performed. Leave current work open.")
        return values


ServicePeriods = forms.formset_factory(
    ServicePeriodForm, extra=2, can_delete=True, max_num=MAX_PERIODS,
    validate_max=True, absolute_max=MAX_PERIODS,
)


def apply_password_policy(form, field, user=None):
    password = form.cleaned_data.get(field)
    if password:
        try:
            validate_password(password, user)
        except ValidationError as exc:
            form.add_error(field, exc)


class LoginForm(forms.Form):
    """Email and password login form."""

    email = forms.EmailField(max_length=255)
    password = forms.CharField(max_length=128, widget=forms.PasswordInput)

    def clean_email(self) -> str:
        return self.cleaned_data["email"].strip().lower()


class RegistrationForm(forms.Form):
    """Start enrollment with a normalized email address."""

    email = forms.EmailField(max_length=255)

    def clean_email(self) -> str:
        return self.cleaned_data["email"].strip().lower()


class CompleteRegistrationForm(forms.Form):
    """Choose a credential as part of mailbox proof."""

    full_name = forms.CharField(min_length=2, max_length=100)
    password = forms.CharField(min_length=8, max_length=128, widget=forms.PasswordInput)
    confirm_password = forms.CharField(min_length=8, max_length=128, widget=forms.PasswordInput)

    def clean_full_name(self) -> str:
        name = self.cleaned_data["full_name"].strip()
        if len(name) < 2:
            raise forms.ValidationError("Full name must be at least 2 characters long.")
        return name

    def clean(self):
        cleaned = super().clean()
        pwd = cleaned.get("password")
        confirm = cleaned.get("confirm_password")
        if pwd and confirm and pwd != confirm:
            self.add_error("confirm_password", "Passwords do not match.")
        return cleaned


class OTPVerificationForm(forms.Form):
    """6-digit OTP verification form."""

    otp = forms.CharField(min_length=6, max_length=6)

    def clean_otp(self) -> str:
        code = self.cleaned_data["otp"].strip()
        if not code.isdigit():
            raise forms.ValidationError("OTP must contain 6 digits.")
        return code


class ForgotPasswordForm(forms.Form):
    """Password recovery request form."""

    email = forms.EmailField(max_length=255)

    def clean_email(self) -> str:
        return self.cleaned_data["email"].strip().lower()


class ResetPasswordForm(forms.Form):
    """Set new password using single-use reset token."""

    token = forms.CharField(max_length=256, widget=forms.HiddenInput)
    new_password = forms.CharField(min_length=8, max_length=128, widget=forms.PasswordInput)
    confirm_password = forms.CharField(min_length=8, max_length=128, widget=forms.PasswordInput)

    def clean(self):
        cleaned = super().clean()
        pwd = cleaned.get("new_password")
        confirm = cleaned.get("confirm_password")
        if pwd and confirm and pwd != confirm:
            self.add_error("confirm_password", "Passwords do not match.")
        apply_password_policy(self, "new_password")
        return cleaned


class ProfileForm(forms.ModelForm):
    """Candidate profile creation and editing form preserving GovMatch normalization rules."""

    category = forms.CharField(required=False, max_length=100)
    education_level = forms.CharField(required=False, max_length=50)
    pwd = forms.CharField(required=False, initial="false")
    ex_serviceman = forms.CharField(required=False, initial="false")

    class Meta:
        model = Profile
        fields = [
            "profile_name",
            "full_name",
            "dob",
            "gender",
            "category",
            "state",
            "education_level",
            "degree",
            "branch",
            "specialization",
            "percentage",
            "cgpa",
            "experience",
            "preferred_sectors",
            "indian_citizen",
            "law_degree_date",
            "law_masters_date",
            "documented_legal_service",
        ]

    def clean(self):
        values = super().clean()
        for key in ("law_degree_date", "law_masters_date"):
            award = values.get(key)
            if award and (award > timezone.localdate() or
                          (values.get("dob") and award <= values["dob"])):
                self.add_error(key, "Enter a completed qualification after your date of birth.")
        if (values.get("law_degree_date") and values.get("law_masters_date")
                and values["law_masters_date"] < values["law_degree_date"]):
            self.add_error("law_masters_date", "Check the order of your law degrees.")
        return values

    def clean_dob(self) -> date:
        dob = self.cleaned_data["dob"]
        today = timezone.localdate()
        min_dob = date(1940, 1, 1)
        max_dob = date(today.year - 15, today.month, today.day)
        if not (min_dob <= dob <= max_dob):
            raise forms.ValidationError(
                f"Date of birth must represent an age between 15 and 80 years ({min_dob} to {max_dob})."
            )
        return dob

    def clean_percentage(self):
        pct = self.cleaned_data.get("percentage")
        if pct is not None and not (0.0 <= pct <= 100.0):
            raise forms.ValidationError("Percentage must be between 0 and 100.")
        return pct

    def clean_cgpa(self):
        cgpa = self.cleaned_data.get("cgpa")
        if cgpa is not None and not (0.0 <= cgpa <= 10.0):
            raise forms.ValidationError("CGPA must be between 0 and 10.")
        return cgpa

    def clean_category(self) -> str | None:
        raw = (self.cleaned_data.get("category") or "").strip()
        if not raw:
            return None
        low = raw.lower()
        if "obc" in low:
            return "OBC"
        if "sc" in low and "st" not in low:
            return "SC"
        if "st" in low:
            return "ST"
        if "ews" in low:
            return "EWS"
        if "general" in low or "unreserved" in low:
            return "General"
        if len(raw) > 20:
            raise forms.ValidationError("Unsupported social category.")
        return raw

    def clean_education_level(self) -> str | None:
        raw = (self.cleaned_data.get("education_level") or "").strip()
        if not raw:
            return None
        mapping = {
            "10th": "10th Standard",
            "10th Standard": "10th Standard",
            "12th": "12th Standard",
            "12th Standard": "12th Standard",
            "Graduation": "Graduate",
            "Graduate": "Graduate",
            "Post Graduation": "Post Graduate",
            "Post Graduate": "Post Graduate",
        }
        return mapping.get(raw, raw)

    def clean_pwd(self) -> bool:
        val = str(self.cleaned_data.get("pwd", "")).strip().lower()
        return val in ("true", "yes", "1", "on")

    def clean_ex_serviceman(self) -> bool:
        val = str(self.cleaned_data.get("ex_serviceman", "")).strip().lower()
        return val in ("true", "yes", "1", "on")

    def save(self, commit: bool = True, user=None):
        profile = super().save(commit=False)
        profile.pwd = self.cleaned_data["pwd"]
        profile.ex_serviceman = self.cleaned_data["ex_serviceman"]
        profile.full_name = (self.cleaned_data.get("full_name") or "").strip() or None
        profile.profile_name = (self.cleaned_data.get("profile_name") or "").strip() or "Primary Profile"
        if user is not None:
            profile.user = user
        profile.is_active = True
        if commit:
            profile.save()
        return profile


class UpdateAccountForm(forms.Form):
    """Account display name update form."""

    full_name = forms.CharField(min_length=1, max_length=200)

    def clean_full_name(self) -> str:
        return self.cleaned_data["full_name"].strip()


class EmailChangeRequestForm(forms.Form):
    """Request OTP verification to change account email address."""

    new_email = forms.EmailField(max_length=255)

    def clean_new_email(self) -> str:
        return self.cleaned_data["new_email"].strip().lower()


class ChangePasswordForm(forms.Form):
    """Authenticated user password change form."""

    current_password = forms.CharField(required=False, max_length=128, widget=forms.PasswordInput)
    new_password = forms.CharField(min_length=8, max_length=128, widget=forms.PasswordInput)
    confirm_password = forms.CharField(min_length=8, max_length=128, widget=forms.PasswordInput)

    def clean(self):
        cleaned = super().clean()
        pwd = cleaned.get("new_password")
        confirm = cleaned.get("confirm_password")
        if pwd and confirm and pwd != confirm:
            self.add_error("confirm_password", "New password and confirmation do not match.")
        apply_password_policy(self, "new_password")
        return cleaned


class NotificationPreferencesForm(forms.Form):
    """Candidate notification preferences form."""

    DEADLINE_CHOICES = [("1d", "1d"), ("3d", "3d"), ("7d", "7d"), ("off", "off")]

    new_jobs = forms.BooleanField(required=False)
    deadline_reminder = forms.ChoiceField(choices=DEADLINE_CHOICES, initial="3d")
    profile_updates = forms.BooleanField(required=False)
    email_notifications = forms.BooleanField(required=False)


class DeleteAccountForm(forms.Form):
    """Explicit confirmation form for permanent account deletion."""

    confirm = forms.CharField(max_length=20)
