
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset
from apps.employees.models import Employee
from apps.assignments.models import AssetAssignment


@transaction.atomic
def assign_asset(*, asset, employee, assigned_by, notes=""):
    """Assign an asset to an employee."""

    asset = Asset.objects.select_for_update().get(pk=asset.pk)
    employee = Employee.objects.select_for_update().get(pk=employee.pk)

    if asset.status != Asset.Status.ACTIVE:
        raise ValidationError(
            "Only active assets can be assigned."
        )

    if not employee.is_active:
        raise ValidationError(
            "Assets cannot be assigned to inactive employees."
        )

    if AssetAssignment.objects.filter(
        asset=asset,
        returned_at__isnull=True,
    ).exists():
        raise ValidationError(
            "This asset is already assigned to an employee."
        )

    return AssetAssignment.objects.create(
        asset=asset,
        employee=employee,
        assigned_at=timezone.now(),
        assigned_by=assigned_by,
        notes=notes,
    )

@transaction.atomic
def return_asset(*, assignment, returned_by):
    """Return an asset from an employee."""

    assignment = AssetAssignment.objects.select_for_update().get(
        pk=assignment.pk
    )

    if assignment.returned_at is not None:
        raise ValidationError(
            "This asset assignment has already been returned."
        )

    assignment.returned_at = timezone.now()
    assignment.returned_by = returned_by

    assignment.save(
        update_fields=["returned_at", "returned_by"]
    )

    return assignment
