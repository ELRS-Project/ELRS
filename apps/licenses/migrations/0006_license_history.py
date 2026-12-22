from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("licenses", "0005_license_renewal")]

    operations = [
        migrations.AddField(
            model_name="licenserenewal",
            name="action_type",
            field=models.CharField(
                max_length=16, default="RENEWAL",
                choices=[
                    ("RENEWAL", "Renewal"), ("CORRECTION", "Correction"),
                    ("CANCELLATION", "Cancellation"), ("LIMIT_CHANGE", "Limit change"),
                ],
            ),
        ),
        migrations.AddField(
            model_name="licenserenewal",
            name="original_renewal",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=models.CASCADE, related_name="changes",
                to="licenses.licenserenewal",
            ),
        ),
        migrations.AlterField(
            model_name="licenserenewal",
            name="previous_expiration_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="licenserenewal",
            name="new_validity_period",
            field=models.CharField(blank=True, max_length=32, choices=[
                ("PERPETUAL", "Perpetual"),
                ("MONTHLY_SUBSCRIPTION", "Monthly Subscription"),
                ("ANNUAL_SUBSCRIPTION", "Annual Subscription"),
                ("MULTI_YEAR_SUBSCRIPTION", "Multi-year Subscription"),
                ("TRIAL", "Trial"),
            ]),
        ),
        migrations.AddConstraint(
            model_name="licenserenewal",
            constraint=models.UniqueConstraint(
                fields=["original_renewal"], condition=models.Q(action_type="CANCELLATION"),
                name="licenses_one_cancellation",
            ),
        ),
        migrations.AddConstraint(
            model_name="licenserenewal",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(action_type__in=["RENEWAL", "LIMIT_CHANGE"], original_renewal__isnull=True)
                    | (models.Q(action_type__in=["CORRECTION", "CANCELLATION"], original_renewal__isnull=False)
                       & ~models.Q(notes=""))
                ),
                name="licenses_change_requires_reason",
            ),
        ),
    ]
