from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.assets.models import Asset


class MaintenanceRecord(models.Model):
    """Represent a maintenance or repair record for an asset."""

    class MaintenanceType(models.TextChoices):
        REPAIR = "REPAIR", "Repair"
        INSPECTION = "INSPECTION", "Inspection"
        PREVENTIVE = "PREVENTIVE", "Preventive maintenance"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        REPORTED = "REPORTED", "Reported"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"

    asset = models.ForeignKey(
        Asset,
        on_delete=models.PROTECT,
        related_name="maintenance_records",
    )

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)

    maintenance_type = models.CharField(
        max_length=20,
        choices=MaintenanceType.choices,
        default=MaintenanceType.REPAIR,
    )

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.REPORTED,
    )

    reported_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    completed_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    performed_by = models.CharField(
        max_length=200,
        blank=True,
    )

    cost = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_maintenance_records",
    )

    class Meta:
        ordering = ["-reported_at"]

    def __str__(self):
        return f"{self.asset} - {self.title}"