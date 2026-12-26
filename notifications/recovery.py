"""Explicit operator resolution; this module never sends mail."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from notifications.models import Alert, DeliveryRecovery


@transaction.atomic
def recover_delivery(
    alert_id, *, expected_claim, action, operator, evidence, workers_stopped, not_delivered=False
):
    if not workers_stopped:
        raise ValidationError("Stop all delivery workers and confirm before recovery.")
    if action not in {"retry", "sent", "suppress"} or not operator.strip() or not evidence.strip():
        raise ValidationError("Action, operator and delivery-provider evidence are required.")
    if action == "retry" and not not_delivered:
        raise ValidationError(
            "Retry requires explicit confirmation that the provider did not accept delivery."
        )
    if len(operator) > 100 or len(evidence) > 500:
        raise ValidationError("Recovery evidence exceeds field limits.")
    alert = Alert.objects.select_for_update().get(pk=alert_id)
    if str(alert.email_claim or "none") != expected_claim:
        raise ValidationError("Claim changed; inspect again before recovery.")
    if alert.email_state not in {Alert.EmailState.SENDING, Alert.EmailState.FAILED}:
        raise ValidationError("Only sending or failed deliveries can be recovered.")
    if alert.email_attempted_at is None or alert.email_attempted_at > timezone.now() - timedelta(
        hours=1
    ):
        raise ValidationError("Delivery must be at least one hour old.")
    DeliveryRecovery.objects.create(
        alert=alert,
        claim=alert.email_claim,
        previous_state=alert.email_state,
        action=action,
        operator=operator.strip(),
        evidence=evidence.strip(),
    )
    alert.email_state = {
        "retry": Alert.EmailState.PENDING,
        "sent": Alert.EmailState.SENT,
        "suppress": Alert.EmailState.SUPPRESSED,
    }[action]
    alert.email_claim = None
    alert.email_sent_at = timezone.now() if action == "sent" else None
    alert.save(update_fields=["email_state", "email_claim", "email_sent_at"])
    return alert
