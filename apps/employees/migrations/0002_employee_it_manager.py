from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("employees", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="employee",
            name="it_manager",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=models.SET_NULL, to=settings.AUTH_USER_MODEL,
                related_name="managed_employees", verbose_name="IT Manager",
                limit_choices_to={"role": "IT_MANAGER", "is_active": True},
            ),
        ),
    ]
