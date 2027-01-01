
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset
from apps.maintenance.models import MaintenanceRecord


@transaction.atomic
def create_maintenance_record(
    *,
    asset,
    title,
    description="",
    maintenance_type=MaintenanceRecord.MaintenanceType.REPAIR,
    created_by,
    performed_by="",
    cost=None,
):
    """Create a maintenance record for an asset."""

    asset = Asset.objects.select_for_update().get(pk=asset.pk)

    if asset.status in [
        Asset.Status.LOST,
        Asset.Status.RETIRED,
    ]:
        raise ValidationError(
            "Maintenance records cannot be created for lost or retired assets."
        )

    return MaintenanceRecord.objects.create(
        asset=asset,
        title=title,
        description=description,
        maintenance_type=maintenance_type,
        created_by=created_by,
        performed_by=performed_by,
        cost=cost,
    )

@transaction.atomic
def start_maintenance(*, record):
    """Start maintenance work for an asset."""

    record = MaintenanceRecord.objects.select_for_update().get(
        pk=record.pk
    )
    asset = Asset.objects.select_for_update().get(
        pk=record.asset_id
    )

    if record.status != MaintenanceRecord.Status.REPORTED:
        raise ValidationError(
            "Only reported maintenance records can be started."
        )

    if asset.status in [
        Asset.Status.LOST,
        Asset.Status.RETIRED,
    ]:
        raise ValidationError(
            "Maintenance cannot be started for lost or retired assets."
        )

    if MaintenanceRecord.objects.filter(
        asset=asset,
        status=MaintenanceRecord.Status.IN_PROGRESS,
    ).exclude(pk=record.pk).exists():
        raise ValidationError(
            "Another maintenance record is already in progress for this asset."
        )

    if asset.status == Asset.Status.MAINTENANCE:
        raise ValidationError(
            "This asset is already marked as under maintenance."
        )

    record.status = MaintenanceRecord.Status.IN_PROGRESS
    record.started_at = timezone.now()
    record.save(update_fields=["status", "started_at"])

    asset.status = Asset.Status.MAINTENANCE
    asset.save(update_fields=["status"])

    return record

@transaction.atomic
def complete_maintenance(*, record):
    """Complete maintenance work for an asset."""

    record = MaintenanceRecord.objects.select_for_update().get(
        pk=record.pk
    )
    asset = Asset.objects.select_for_update().get(
        pk=record.asset_id
    )

    if record.status != MaintenanceRecord.Status.IN_PROGRESS:
        raise ValidationError(
            "Only maintenance records in progress can be completed."
        )

    record.status = MaintenanceRecord.Status.COMPLETED
    record.completed_at = timezone.now()
    record.save(update_fields=["status", "completed_at"])

    if asset.status == Asset.Status.MAINTENANCE:
        asset.status = Asset.Status.ACTIVE
        asset.save(update_fields=["status"])

    return record
