from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from apps.assets.models import Asset
from apps.employees.models import Employee
from core.decorators import admin_required, it_management_required
from .forms import LicenseAssignmentForm, LicenseChangeForm, LicenseForm, LicenseRenewalForm
from .models import License, LicenseAssignment, LicenseRenewal
from .permissions import can_manage_assignment, managed_employees


@login_required
def license_list(request):
    """Display a searchable, sortable and paginated list of software licenses."""
    licenses = License.with_usage()
    search_query = request.GET.get("search", "").strip()
    status = request.GET.get("status", "")
    usage = request.GET.get("usage", "")
    license_type = request.GET.get("license_type", "")
    validity_period = request.GET.get("validity_period", "")

    if license_type in License.LicenseType.values:
        licenses = licenses.filter(license_type=license_type)
    elif license_type == "unspecified":
        licenses = licenses.filter(license_type="")

    if validity_period in License.ValidityPeriod.values:
        licenses = licenses.filter(validity_period=validity_period)
    elif validity_period == "unspecified":
        licenses = licenses.filter(validity_period="")

    if search_query:
        licenses = licenses.filter(Q(name__icontains=search_query) | Q(vendor__icontains=search_query))

    today = timezone.localdate()
    filters = License.status_filters(today)
    if status in filters:
        licenses = licenses.filter(filters[status])

    if usage == "full":
        licenses = licenses.filter(usage_count=F("seat_limit"))
    elif usage == "free":
        licenses = licenses.filter(usage_count__lt=F("seat_limit"))
    elif usage == "used":
        licenses = licenses.filter(usage_count__gt=0)
    elif usage == "unused":
        licenses = licenses.filter(usage_count=0)
    elif usage == "inactive" and request.user.is_it_manager:
        inactive = LicenseAssignment.objects.filter(employee__is_active=False).order_by().values("license_id")
        licenses = licenses.filter(pk__in=inactive)

    sort_options = {
        "name": "Software",
        "vendor": "Vendor",
        "usage_count": "Used / limit",
        "purchase_date": "Purchased",
        "expiration_date": "Expires",
    }
    sort = request.GET.get("sort", "name")
    sort_field = sort.removeprefix("-")
    if sort_field not in sort_options:
        sort = sort_field = "name"
    licenses = licenses.order_by(sort, "pk")

    params = request.GET.copy()
    params.pop("page", None)
    pagination_query = params.urlencode()
    params.pop("sort", None)
    reset_sort_url = f"?{params.urlencode()}"

    table_columns = []
    for key, label in sort_options.items():
        params["sort"] = f"-{key}" if sort == key else key
        table_columns.append({
            "label": label,
            "sortable": True,
            "sort_key": key,
            "sort_url": f"?{params.urlencode()}",
        })
    table_columns.extend([
        {"label": "Status", "sortable": False, "width": "155px"},
        {"label": "Actions", "sortable": False, "width": "110px", "center": True},
    ])

    context = {
        "page_obj": Paginator(licenses, 20).get_page(request.GET.get("page")),
        "search_query": search_query,
        "selected_status": status,
        "statuses": License.Status.choices,
        "selected_usage": usage,
        "license_types": License.LicenseType.choices,
        "validity_periods": License.ValidityPeriod.choices,
        "selected_license_type": license_type,
        "selected_validity_period": validity_period,
        "today": today,
        "page_title": "Licenses",
        "page_description": "Manage software licenses and seat usage",
        "page_action_url": reverse("licenses:license_create") if request.user.is_admin else None,
        "page_action_label": "Add License",
        "table_title": "License list",
        "table_columns": table_columns,
        "table_row_template": "licenses/components/license_rows.html",
        "table_empty_message": "No licenses found.",
        "table_count_label": "licenses",
        "current_sort": sort_field,
        "sort_descending": sort.startswith("-"),
        "sort_active": "sort" in request.GET,
        "reset_sort_url": reset_sort_url,
        "filter_fields_template": "licenses/components/license_filters.html",
        "pagination_query": pagination_query,
    }
    return render(request, "licenses/license_list.html", context)


@login_required
def license_detail(request, pk):
    """Display license dates, seat usage and assignments for IT management."""
    license = get_object_or_404(License.with_usage(), pk=pk)
    assignments = []
    if request.user.is_it_manager:
        assignments = license.assignments.select_related("employee__it_manager", "asset")
        for assignment in assignments:
            assignment.can_release = can_manage_assignment(request.user, assignment.employee)
    return render(request, "licenses/license_detail.html", {
        "license": license,
        "assignments": assignments,
        "renewals": license.renewals.all() if request.user.is_it_manager else None,
        "latest_renewal": license.latest_renewal() if request.user.is_admin else None,
        "history_mismatch": request.user.is_admin and not license.history_matches(),
        "today": timezone.localdate(),
    })


@admin_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def license_renew(request, pk):
    """Renew the locked license and record the terms without changing assignments."""
    license = get_object_or_404(License.objects.select_for_update(), pk=pk)
    if not license.can_renew:
        messages.warning(request, "Only started licenses with an expiration date can be renewed.")
        return redirect("licenses:license_detail", pk=pk)

    form = LicenseRenewalForm(license, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        form.save(request.user)
        messages.success(request, f"License {license} renewed successfully.")
        return redirect("licenses:license_detail", pk=pk)
    return render(request, "licenses/license_renew.html", {"license": license, "form": form})


@admin_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def license_change(request, pk, action, renewal_pk=None):
    """Apply a limit change or act on the newest outstanding renewal of this license."""
    license = get_object_or_404(License.objects.select_for_update(), pk=pk)
    actions = LicenseRenewal.ActionType
    titles = {
        actions.LIMIT_CHANGE: "Change limit",
        actions.CORRECTION: "Correct renewal",
        actions.CANCELLATION: "Undo renewal",
    }
    original = None
    if action == actions.LIMIT_CHANGE:
        if license.purchase_date > timezone.localdate():
            raise Http404
    else:
        original = license.latest_renewal()
        if not original or original.pk != renewal_pk:
            raise Http404

    form = LicenseChangeForm(license, action, original, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        form.save(request.user)
        messages.success(request, "License updated. The change was recorded in license history.")
        return redirect("licenses:license_detail", pk=pk)
    return render(request, "licenses/license_change.html", {
        "license": license, "form": form, "page_title": titles[action],
        "today": timezone.localdate(),
        "restored_period": original.get_previous_validity_period_display() if original else None,
    })


@admin_required
def license_create(request):
    """Handle the creation of a software license."""
    return _license_form(request)


@admin_required
@transaction.atomic
def license_edit(request, pk):
    """Update an existing license while protecting its seat limit."""
    return _license_form(request, get_object_or_404(License.objects.select_for_update(), pk=pk))


def _license_form(request, license=None):
    """Render the shared license form and save valid submissions."""
    editing = license is not None
    form = LicenseForm(request.POST if request.method == "POST" else None, instance=license)
    if request.method == "POST" and form.is_valid():
        license = form.save()
        action = "updated" if editing else "created"
        messages.success(request, f"License {license} {action} successfully.")
        return redirect("licenses:license_detail", pk=license.pk)

    return render(request, "licenses/license_form.html", {
        "form": form,
        "license": license,
        "page_title": "Edit license" if editing else "Add license",
    })


@admin_required
def license_delete(request, pk):
    """Show the confirmation page and delete the license on POST."""
    license = get_object_or_404(License, pk=pk)
    if request.method == "POST":
        license.delete()
        messages.success(request, "License deleted successfully.")
        return redirect("licenses:license_list")
    return render(request, "licenses/license_confirm_delete.html", {"license": license})


def _can_assign(request, license):
    """Recheck validity and capacity after locking the selected license."""
    if not license.target_fields:
        messages.error(request, license.assignment_rule)
        return False
    if license.is_expired or license.purchase_date > timezone.localdate():
        messages.error(request, "Only active licenses can be assigned.")
        return False
    if license.available_seats <= 0:
        messages.error(request, f"No {license.unit_label} available.")
        return False
    return True


@it_management_required
@transaction.atomic
def license_assign(request, pk):
    """Assign available seats to employees, equipment and offices."""
    license = get_object_or_404(License.objects.select_for_update(), pk=pk)
    if not _can_assign(request, license):
        return redirect("licenses:license_detail", pk=pk)

    form = LicenseAssignmentForm(
        license, request.POST if request.method == "POST" else None,
        employee_choices=managed_employees(request.user),
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "License assigned successfully.")
        return redirect("licenses:license_detail", pk=pk)

    offices = (
        LicenseAssignment.objects.filter(license__license_type=license.license_type)
        .exclude(office="").order_by("office").values_list("office", flat=True).distinct()
    )
    return render(request, "licenses/license_assign.html", {
        "license": license,
        "form": form,
        "offices": offices,
    })


def _confirm_release(request, assignment, return_url):
    """Show the selected assignment and release its seat only after confirmation."""
    if not can_manage_assignment(request.user, assignment.employee):
        raise PermissionDenied
    if request.method == "POST" and request.POST.get("confirm") == "release":
        assignment.delete()
        messages.success(request, f"Released units: {assignment.units}.")
        return redirect(return_url)

    return render(request, "licenses/license_confirm_release.html", {
        "assignment": assignment,
        "license": assignment.license,
        "return_url": return_url,
    })


@it_management_required
@require_http_methods(["GET", "POST"])
def license_release(request, pk, assignment_pk):
    """Confirm a seat release from the selected license's detail page."""
    assignment = get_object_or_404(LicenseAssignment, pk=assignment_pk, license_id=pk)
    return _confirm_release(request, assignment, reverse("licenses:license_detail", args=[pk]))


def _assignment_target(kind, pk):
    """Resolve the target and return its detail route and assignment form field."""
    if kind == "employee":
        return get_object_or_404(Employee, pk=pk), "employees:employee_detail", "employees"
    if kind == "asset":
        return get_object_or_404(Asset, pk=pk), "assets:asset_detail", "assets"
    raise Http404


@it_management_required
@require_POST
@transaction.atomic
def target_assign(request, kind, pk):
    """Assign a selected license to the employee or asset identified by the URL."""
    target, detail, field = _assignment_target(kind, pk)
    if kind == "employee" and not can_manage_assignment(request.user, target):
        raise PermissionDenied
    license_id = request.POST.get("license_id", "")
    if not license_id.isdecimal() or len(license_id) > 19 or int(license_id) > 2**63 - 1:
        messages.error(request, "Select a valid license.")
        return redirect(detail, pk=pk)

    license = get_object_or_404(License.objects.select_for_update(), pk=license_id)
    if _can_assign(request, license):
        form = LicenseAssignmentForm(
            license, {field: [target.pk]}, employee_choices=managed_employees(request.user),
        )
        if form.is_valid():
            form.save()
            messages.success(request, f"Assigned {license} to {target}.")
        else:
            messages.error(request, "Check the license type, available units and existing assignments.")
    return redirect(detail, pk=pk)


@it_management_required
@require_http_methods(["GET", "POST"])
def target_release(request, kind, pk, assignment_pk):
    """Confirm a seat release for the employee or asset on this page."""
    target, detail, _ = _assignment_target(kind, pk)
    assignment = get_object_or_404(target.license_assignments, pk=assignment_pk)
    return _confirm_release(request, assignment, reverse(detail, args=[pk]))
