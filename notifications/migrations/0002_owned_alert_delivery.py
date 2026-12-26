from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def require_owned_alerts(apps, schema_editor):
    Alert = apps.get_model("notifications", "Alert")
    if Alert.objects.using(schema_editor.connection.alias).filter(user__isnull=True).exists():
        raise RuntimeError(
            "Unassigned alerts require an explicit ownership review before Phase 8 migration. "
            "No rows were assigned or discarded."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("notifications", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]
    operations = [
        migrations.RunPython(require_owned_alerts, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="alert",
            name="user",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="alerts",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="alert", name="read_at", field=models.DateTimeField(blank=True, null=True)
        ),
        migrations.AddField(
            model_name="alert",
            name="event_key",
            field=models.CharField(blank=True, max_length=64, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="alert", name="deadline_on", field=models.DateField(blank=True, null=True)
        ),
        migrations.AddField(
            model_name="alert",
            name="email_state",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("sending", "Claimed for delivery"),
                    ("sent", "Sent"),
                    ("failed", "Failed; review required"),
                    ("suppressed", "Not queued"),
                ],
                db_index=True,
                default="suppressed",
                max_length=12,
            ),
        ),
        migrations.AddField(
            model_name="alert",
            name="email_attempted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="alert",
            name="email_sent_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
