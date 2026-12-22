from django.core.validators import MinValueValidator
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("assets", "0002_asset_server_cores"),
        ("licenses", "0003_license_type_validity_period"),
    ]

    operations = [
        migrations.AddField(
            model_name="licenseassignment", name="units",
            field=models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)]),
        ),
        migrations.AddConstraint(
            model_name="licenseassignment",
            constraint=models.CheckConstraint(condition=models.Q(units__gte=1), name="licenses_positive_units"),
        ),
    ]
