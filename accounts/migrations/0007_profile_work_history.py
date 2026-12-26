from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0006_sensitiveactionchallenge")]
    operations = [
        migrations.AddField(
            model_name="profile", name="work_history",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
