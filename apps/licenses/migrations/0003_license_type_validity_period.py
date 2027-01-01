from django.db import migrations, models


def mark_perpetual_licenses(apps, schema_editor):
    """Preserve the previous meaning of an empty expiration date."""
    License = apps.get_model("licenses", "License")
    License.objects.using(schema_editor.connection.alias).filter(
        expiration_date__isnull=True
    ).update(validity_period="PERPETUAL")


class Migration(migrations.Migration):
    dependencies = [("licenses", "0002_license_assignments")]

    operations = [
        migrations.AddField(
            model_name="license",
            name="license_type",
            field=models.CharField(
                max_length=32,
                default="",
                choices=[
                    ("PER_USER", "Per User"),
                    ("PER_DEVICE", "Per Device"),
                    ("PER_SERVER", "Per Server"),
                    ("PER_CORE", "Per Core"),
                    ("CONCURRENT", "Concurrent"),
                    ("FLOATING", "Floating"),
                    ("SITE_LICENSE", "Site License"),
                    ("ENTERPRISE", "Enterprise"),
                    ("OEM", "OEM"),
                    ("VOLUME_LICENSE", "Volume License"),
                ],
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="license",
            name="validity_period",
            field=models.CharField(
                max_length=32,
                default="",
                choices=[
                    ("PERPETUAL", "Perpetual"),
                    ("MONTHLY_SUBSCRIPTION", "Monthly Subscription"),
                    ("ANNUAL_SUBSCRIPTION", "Annual Subscription"),
                    ("MULTI_YEAR_SUBSCRIPTION", "Multi-year Subscription"),
                    ("TRIAL", "Trial"),
                ],
            ),
            preserve_default=False,
        ),
        migrations.RunPython(mark_perpetual_licenses, migrations.RunPython.noop),
    ]
