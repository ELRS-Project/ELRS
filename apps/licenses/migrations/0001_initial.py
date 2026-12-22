from django.core.validators import MinValueValidator
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="License",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, verbose_name="Software name")),
                ("vendor", models.CharField(blank=True, max_length=100)),
                ("seat_limit", models.PositiveIntegerField(validators=[MinValueValidator(1)])),
                ("used_seats", models.PositiveIntegerField(default=0)),
                ("purchase_date", models.DateField()),
                ("expiration_date", models.DateField(
                    blank=True, null=True, help_text="Leave blank for a perpetual license.",
                )),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["name", "pk"],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(seat_limit__gte=1, used_seats__lte=models.F("seat_limit")),
                        name="licenses_valid_seats",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(expiration_date__isnull=True)
                        | models.Q(expiration_date__gte=models.F("purchase_date")),
                        name="licenses_valid_dates",
                    ),
                ],
            },
        ),
    ]
