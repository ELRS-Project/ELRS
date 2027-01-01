from collections import Counter
from datetime import timedelta
from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db.models import Count, F, FloatField, Q
from django.db.models.functions import Cast
from django.urls import reverse

from apps.assets.models import Asset, AssetCategory
from apps.employees.models import Employee
from apps.licenses.models import License, LicenseAssignment, LicenseRenewal


def asset_counts():
    """Count devices by status in one query."""
    return dict(Asset.objects.order_by().values_list("status").annotate(n=Count("pk")))


def equipment_overview(counts):
    """Build the company equipment summary for IT management."""
    return {
        "asset_segments": asset_segments(counts),
        "asset_total": sum(counts.values()),
        "categories": breakdown_rows(category_breakdown(), "assets:asset_list", "category"),
        "recent_assets": Asset.objects.select_related("category").order_by("-created_at", "-pk")[:5],
    }


def employee_overview(user, today):
    """Keep personal assignments separate from the company equipment catalog."""
    profile = Employee.objects.select_related("it_manager__employee_profile").filter(user=user).first()
    rows = []
    equipment = []
    if profile:
        assignments = getattr(profile, "equipment_assignments", None)
        if assignments is not None:
            equipment = list(assignments.filter(
                returned_at__isnull=True,
            ).select_related("asset__category").order_by("-issued_at", "-pk"))
        rows = list(profile.license_assignments.select_related("license").order_by(
            F("license__expiration_date").asc(nulls_last=True), "license__name", "pk"
        ))
    window_end = today + timedelta(days=License.WARNING_DAYS)
    dates = [row.license.expiration_date for row in rows
             if row.license.expiration_date and row.license.purchase_date <= today]
    return {
        "profile": profile,
        "personal_equipment": equipment,
        "personal_licenses": rows,
        "personal_expiring": sum(today <= day <= window_end for day in dates),
        "personal_expired": sum(day < today for day in dates),
    }


def manager_overview(user, today, params):
    """Count direct employee assignments, keeping shared assets out of personal totals."""
    staff = user.managed_employees.all()
    assignments = LicenseAssignment.objects.filter(employee__it_manager=user)
    filters = License.status_filters(today)
    expired = Q(license_id__in=License.objects.filter(filters["expired"]).values("pk"))
    expiring = Q(license_id__in=License.objects.filter(filters["critical"] | filters["soon"]).values("pk"))
    inactive = Q(employee__is_active=False)
    totals = assignments.aggregate(
        total=Count("pk"), expired=Count("pk", filter=expired),
        expiring=Count("pk", filter=expiring), inactive=Count("pk", filter=inactive),
    )
    reviews = {"expired": expired, "expiring": expiring, "inactive": inactive}
    review = params.get("review", "")
    if review in reviews:
        assignments = assignments.filter(reviews[review])
    else:
        review = ""
    assignments = assignments.select_related("employee", "license").order_by(
        F("license__expiration_date").asc(nulls_last=True), "license__name", "pk",
    )
    return {
        "my_resources": True,
        "staff_counts": staff.aggregate(total=Count("pk"), active=Count("pk", filter=Q(is_active=True))),
        "my_employees": staff.annotate(licenses=Count("license_assignments")).order_by(
            "last_name", "first_name", "pk",
        )[:8],
        "assignment_totals": totals,
        "review": review,
        "assignment_page": Paginator(assignments, 10).get_page(params.get("page")),
    }


def manager_summary():
    """Include managers without staff and count employees independently of license rows."""
    User = get_user_model()
    managers = User.objects.filter(role=User.Role.IT_MANAGER, is_active=True).annotate(
        staff_count=Count("managed_employees", distinct=True),
        license_count=Count("managed_employees__license_assignments"),
    ).order_by("-staff_count", "last_name", "username")
    unassigned = Employee.objects.filter(it_manager__isnull=True).aggregate(
        staff_count=Count("pk", distinct=True), license_count=Count("license_assignments"),
    )
    return {"it_managers": managers, "unassigned": unassigned}


def category_breakdown():
    """Roll up direct asset counts through all ancestors without querying each level."""
    categories = AssetCategory.objects.annotate(total=Count("assets")).values_list(
        "pk", "name", "parent_id", "total"
    )
    nodes = {pk: (name, parent, total) for pk, name, parent, total in categories}
    totals = Counter()
    for pk, (_, parent, total) in nodes.items():
        seen = set()
        while parent in nodes and parent not in seen:
            seen.add(pk)
            pk = parent
            parent = nodes[pk][1]
        totals[pk] += total
    return [(nodes[pk][0], count, pk) for pk, count in totals.most_common()]


def breakdown_rows(groups, route, key, **params):
    """Link chart bars to their matching inventory or employee list."""
    peak = max((count for _, count, _ in groups), default=0) or 1
    return [
        {"label": label, "count": count, "percent": round(100 * count / peak),
         "url": reverse(route) + "?" + urlencode({**params, key: value})}
        for label, count, value in groups if count
    ]


def asset_segments(counts):
    """Build clickable segments of a normalized SVG ring."""
    total = sum(counts.values())
    start = 0
    segments = []
    for value, label in Asset.Status.choices:
        count = counts.get(value, 0)
        size = count * 100 / total if total else 0
        segments.append({
            "status": value, "label": label, "count": count,
            "size": f"{size:.5f}", "offset": f"{-start:.5f}",
        })
        start += size
    return segments


def upcoming_rows(items, field, today):
    """Attach the number of calendar days remaining to each deadline."""
    return [
        {"item": item, "date": getattr(item, field), "days": (getattr(item, field) - today).days}
        for item in items
    ]


def management_overview(user, today):
    """Prepare operational statistics, deadlines and shortcuts for IT management."""
    end = today + timedelta(days=License.WARNING_DAYS)
    filters = License.status_filters(today)
    valid = filters["active"] | filters["soon"] | filters["critical"] | filters["perpetual"]
    stats = License.objects.aggregate(
        total=Count("pk"), valid=Count("pk", filter=valid),
        expired=Count("pk", filter=filters["expired"]),
        critical=Count("pk", filter=filters["critical"]),
        soon=Count("pk", filter=filters["soon"]),
    )
    inventory = License.with_usage()
    ranked = inventory.filter(valid, usage_count__gt=0).annotate(
        ratio=Cast("usage_count", FloatField()) / F("seat_limit")
    ).order_by("-ratio", "name", "pk")[:5]
    utilization = [
        {"license": item, "percent": min(100, int(item.ratio * 100)),
         "color": "danger" if item.ratio >= 1 else "warning" if item.ratio >= .8 else "primary"}
        for item in ranked
    ]
    assets = asset_counts()
    staff = Employee.objects.aggregate(total=Count("pk"), active=Count("pk", filter=Q(is_active=True)))
    cards = [
        ("Employees", staff["total"], staff["active"], "active", "employees:employee_list", "people"),
        ("Equipment", sum(assets.values()), assets.get(Asset.Status.ACTIVE, 0), "active", "assets:asset_list", "device"),
        ("Licenses", stats["total"], stats["valid"], "valid", "licenses:license_list", "key"),
    ]
    departments = []
    if user.is_admin:
        accounts = get_user_model().objects.aggregate(total=Count("pk"), active=Count("pk", filter=Q(is_active=True)))
        cards.append(("Users", accounts["total"], accounts["active"], "active", "accounts:user_list", "user"))
        groups = Employee.objects.filter(is_active=True).values("department").annotate(n=Count("pk")).order_by("-n", "department")
        departments = breakdown_rows(
            [(row["department"], row["n"], row["department"]) for row in groups],
            "employees:employee_list", "department", status="active",
        )

    licenses_url = reverse("licenses:license_list")
    assets_url = reverse("assets:asset_list")
    warranties = Asset.objects.filter(warranty_end_date__range=(today, end)).order_by("warranty_end_date", "pk")
    expiring = License.objects.filter(filters["critical"] | filters["soon"]).order_by("expiration_date", "pk")
    inactive = LicenseAssignment.objects.filter(employee__is_active=False).order_by().values("license_id")
    alerts = [
        ("Expired licenses", stats["expired"], "danger", licenses_url + "?status=expired"),
        ("Expired with allocated units", inventory.filter(filters["expired"], usage_count__gt=0).count(),
         "danger", licenses_url + "?status=expired&usage=used"),
        ("Lost equipment", assets.get(Asset.Status.LOST, 0), "danger", assets_url + "?status=LOST"),
        ("License expiry · 0–7 days", stats["critical"], "urgent", licenses_url + "?status=critical"),
        ("Licenses assigned to inactive employees", License.objects.filter(pk__in=inactive).count(),
         "urgent", licenses_url + "?usage=inactive"),
        ("Fully allocated licenses", inventory.filter(usage_count=F("seat_limit")).count(),
         "urgent", licenses_url + "?usage=full"),
        ("License expiry · 8–30 days", stats["soon"], "warning", licenses_url + "?status=soon"),
        ("Warranties ending within 30 days", warranties.count(), "warning", assets_url + "?review=warranty"),
        ("Equipment in maintenance", assets.get(Asset.Status.MAINTENANCE, 0), "warning", assets_url + "?status=MAINTENANCE"),
        ("Unused licenses", inventory.filter(usage_count=0).count(), "primary", licenses_url + "?usage=unused"),
        ("Missing serial numbers", Asset.objects.filter(Q(serial_number__isnull=True) | Q(serial_number="")).count(),
         "primary", assets_url + "?review=serial"),
    ]
    return {
        **equipment_overview(assets),
        "cards": cards,
        "departments": departments, "utilization": utilization,
        "deadlines": {key: stats[key] for key in ("expired", "critical", "soon")},
        "alerts": [row for row in alerts if row[1]],
        "license_dates": upcoming_rows(expiring[:5], "expiration_date", today),
        "warranty_dates": upcoming_rows(warranties[:5], "warranty_end_date", today),
        "recent_changes": LicenseRenewal.objects.select_related("license").order_by("-renewal_date", "-pk")[:5],
    }
