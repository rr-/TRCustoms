from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("levels", "0023_level_release_date")]

    operations = [
        migrations.AddField(
            model_name="level",
            name="has_creative_ai",
            field=models.BooleanField(default=False),
        ),
    ]
