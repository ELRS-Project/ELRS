from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("licenses", "0001_initial"),
        ("assets", "0001_initial"),
        ("employees", "0001_initial"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="license", name="licenses_valid_seats"),
        migrations.RenameField(model_name="license", old_name="used_seats", new_name="legacy_seats"),
        migrations.AddConstraint(
            model_name="license",
            constraint=models.CheckConstraint(
                condition=models.Q(seat_limit__gte=1, legacy_seats__lte=models.F("seat_limit")),
                name="licenses_valid_seats",
            ),
        ),
        migrations.CreateModel(
            name="LicenseAssignment",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("office", models.CharField(blank=True, max_length=120)),
                ("assigned_at", models.DateTimeField(auto_now_add=True)),
                ("license", models.ForeignKey(
                    on_delete=models.CASCADE, related_name="assignments", to="licenses.license",
                )),
                ("employee", models.ForeignKey(
                    blank=True, null=True, on_delete=models.CASCADE,
                    related_name="license_assignments", to="employees.employee",
                )),
                ("asset", models.ForeignKey(
                    blank=True, null=True, on_delete=models.CASCADE,
                    related_name="license_assignments", to="assets.asset",
                )),
            ],
            options={
                "ordering": ["-assigned_at", "-pk"],
                "constraints": [
                    models.CheckConstraint(
                        condition=(
                            models.Q(employee__isnull=False, asset__isnull=True, office="")
                            | models.Q(employee__isnull=True, asset__isnull=False, office="")
                            | (models.Q(employee__isnull=True, asset__isnull=True) & ~models.Q(office=""))
                        ),
                        name="licenses_one_target",
                    ),
                    models.UniqueConstraint(fields=["license", "employee"], name="licenses_unique_employee"),
                    models.UniqueConstraint(fields=["license", "asset"], name="licenses_unique_asset"),
                    models.UniqueConstraint(
                        fields=["license", "office"], condition=~models.Q(office=""), name="licenses_unique_office",
                    ),
                ],
            },
        ),
    ]
