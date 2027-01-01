from django.core.validators import MinValueValidator
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("assets", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="asset", name="is_server",
            field=models.BooleanField(default=False, verbose_name="Server"),
        ),
        migrations.AddField(
            model_name="asset", name="core_count",
            field=models.PositiveIntegerField(
                null=True, blank=True, validators=[MinValueValidator(1)], verbose_name="CPU cores",
            ),
        ),
    ]
