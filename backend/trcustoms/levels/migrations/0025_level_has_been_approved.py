from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("levels", "0024_level_has_creative_ai")]

    operations = [
        migrations.AddField(
            model_name="level",
            name="has_been_approved",
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.RunSQL(
            "UPDATE levels_level SET has_been_approved = TRUE "
            "WHERE is_approved OR announced_at IS NOT NULL",
            migrations.RunSQL.noop,
        ),
    ]
