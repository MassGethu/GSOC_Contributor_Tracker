from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tracker", "0011_help_requests")]

    operations = [
        migrations.AddField(
            model_name="document",
            name="drive_url",
            field=models.URLField(blank=True, max_length=400),
        ),
    ]
