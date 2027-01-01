from django.db.models import F
from django.utils import timezone

from apps.assets.models import Asset
from .models import License
from .permissions import can_manage_assignment


def license_panel(user, target):
    """Prepare assigned licenses and eligible choices for an employee or asset."""
    today = timezone.localdate()
    is_asset = isinstance(target, Asset)
    active = target.status == Asset.Status.ACTIVE if is_asset else target.is_active
    assignments = target.license_assignments.select_related("license")
    choices = License.objects.none()
    can_manage = can_manage_assignment(user, None if is_asset else target)
    if can_manage and active:
        candidates = (
            License.with_usage()
            .filter(purchase_date__lte=today, usage_count__lt=F("seat_limit"))
            .exclude(expiration_date__lt=today)
            .exclude(pk__in=target.license_assignments.values("license_id"))
        )
        choices = []
        for license in candidates:
            units = license.asset_units(target) if is_asset else int("employees" in license.target_fields)
            if 0 < units <= license.available_seats:
                choices.append(license)

    return {
        "kind": "asset" if is_asset else "employee",
        "pk": target.pk,
        "active": active,
        "can_manage": can_manage,
        "assignments": assignments,
        "choices": choices,
        "today": today,
    }
