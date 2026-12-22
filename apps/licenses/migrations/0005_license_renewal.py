from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import migrations, models


PERIODS = [
    ("PERPETUAL", "Perpetual"),
    ("MONTHLY_SUBSCRIPTION", "Monthly Subscription"),
    ("ANNUAL_SUBSCRIPTION", "Annual Subscription"),
    ("MULTI_YEAR_SUBSCRIPTION", "Multi-year Subscription"),
    ("TRIAL", "Trial"),
]


class Migration(migrations.Migration):
    dependencies = [
        ("licenses", "0004_assignment_units"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="LicenseRenewal",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("username", models.CharField(max_length=150)),
                ("renewal_date", models.DateField()),
                ("previous_expiration_date", models.DateField()),
                ("new_expiration_date", models.DateField(blank=True, null=True)),
                ("previous_seat_limit", models.PositiveIntegerField()),
                ("new_seat_limit", models.PositiveIntegerField(validators=[MinValueValidator(1)])),
                ("previous_validity_period", models.CharField(blank=True, choices=PERIODS, max_length=32)),
                ("new_validity_period", models.CharField(choices=PERIODS, max_length=32)),
                ("notes", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("license", models.ForeignKey(on_delete=models.CASCADE, related_name="renewals", to="licenses.license")),
                ("renewed_by", models.ForeignKey(null=True, on_delete=models.SET_NULL, to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-renewal_date", "-pk"]},
        ),
    ]
