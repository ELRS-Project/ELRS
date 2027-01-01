from django.contrib import messages

from apps.employees.models import Employee
from apps.assets.models import Asset
from core.decorators import it_management_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.urls import reverse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST

from apps.assignments.models import AssetAssignment
from apps.assignments.forms import (
    AssetAssignmentForm,
    EmployeeAssignmentHistoryFilterForm,
    AssetAssignmentHistoryFilterForm,
)
from apps.assignments.services import assign_asset, return_asset

@it_management_required
def assignment_create_view(request):
    """Create an equipment assignment."""

    if request.method == "POST":
        form = AssetAssignmentForm(request.POST)

        if form.is_valid():
            try:
                assign_asset(
                    asset=form.cleaned_data["asset"],
                    employee=form.cleaned_data["employee"],
                    assigned_by=request.user,
                    notes=form.cleaned_data["notes"],
                )
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(
                    request,
                    "Equipment has been successfully assigned.",
                )
                return redirect("assignments:assignment_create")

    else:
        form = AssetAssignmentForm(
            initial={
                "employee": request.GET.get("employee"),
                "asset": request.GET.get("asset"),
            }
        )

    return render(
        request,
        "assignments/assignment_form.html",
        {
            "form": form,
            "page_title": "Assign equipment",
        },
    )


@login_required
def assignment_list(request):
    """Display and filter equipment assignments."""

    assignments = AssetAssignment.objects.select_related(
        "asset",
        "employee",
    ).all()

    # Read filter parameters
    search_query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")

    # Apply search filter
    if search_query:
        assignments = assignments.filter(
            Q(asset__asset_tag__icontains=search_query)
            | Q(asset__manufacturer__icontains=search_query)
            | Q(asset__model__icontains=search_query)
            | Q(employee__first_name__icontains=search_query)
            | Q(employee__last_name__icontains=search_query)
        )

    # Apply status filter
    if status == "ACTIVE":
        assignments = assignments.filter(returned_at__isnull=True)
    elif status == "RETURNED":
        assignments = assignments.filter(returned_at__isnull=False)

    # Configure available sorting options
    sort_options = {
        "asset_tag": ("asset__asset_tag",),
        "equipment": ("asset__manufacturer", "asset__model"),
        "employee": ("employee__last_name", "employee__first_name"),
        "assigned_at": ("assigned_at",),
        "returned_at": ("returned_at",),
        "status": ("returned_at",),
    }

    sort_active = "sort" in request.GET
    sort_parameter = request.GET.get("sort", "-assigned_at")

    sort_descending = sort_parameter.startswith("-")
    sort_field = sort_parameter.lstrip("-")

    if sort_field not in sort_options:
        sort_field = "assigned_at"
        sort_descending = True

    order_by_fields = sort_options[sort_field]

    if sort_descending:
        order_by_fields = tuple(
            f"-{field}" for field in order_by_fields
        )

    assignments = assignments.order_by(*order_by_fields)

    # Configure table columns
    table_columns = [
        {
            "label": "Asset tag",
            "sort_key": "asset_tag",
            "sortable": True,
            "width": "13%",
        },
        {
            "label": "Equipment",
            "sort_key": "equipment",
            "sortable": True,
            "width": "19%",
        },
        {
            "label": "Employee",
            "sort_key": "employee",
            "sortable": True,
            "width": "17%",
        },
        {
            "label": "Assigned date",
            "sort_key": "assigned_at",
            "sortable": True,
            "width": "15%",
        },
        {
            "label": "Returned date",
            "sort_key": "returned_at",
            "sortable": True,
            "width": "15%",
        },
        {
            "label": "Status",
            "sort_key": "status",
            "sortable": True,
            "width": "11%",
        },
        {
            "label": "Actions",
            "sortable": False,
            "width": "110px",
            "center": True,
        },
    ]

    # Generate sorting URLs while preserving active filters
    for column in table_columns:
        if column["sortable"]:
            query_params = request.GET.copy()
            query_params.pop("page", None)

            column_sort = column["sort_key"]

            if column_sort == sort_field and not sort_descending:
                query_params["sort"] = f"-{column_sort}"
            else:
                query_params["sort"] = column_sort

            column["sort_url"] = f"?{query_params.urlencode()}"

    # Generate sorting reset URL
    reset_params = request.GET.copy()
    reset_params.pop("sort", None)
    reset_params.pop("page", None)

    reset_sort_url = f"?{reset_params.urlencode()}"

    # Paginate results
    paginator = Paginator(assignments, 20)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    # Generate pagination query parameters
    pagination_params = request.GET.copy()
    pagination_params.pop("page", None)

    pagination_query = pagination_params.urlencode()

    context = {
        # Module-specific data
        "page_obj": page_obj,
        "search_query": search_query,
        "selected_status": status,
        "status_choices": [
            ("ACTIVE", "Active"),
            ("RETURNED", "Returned"),
        ],

        # Page header configuration
        "page_title": "Assignments",
        "page_description": "Manage equipment assignments to employees.",
        "page_action_url": (
            reverse("assignments:assignment_create")
            if request.user.is_it_manager else None
        ),
        "page_action_label": "Assign Equipment",

        # Table configuration
        "table_title": "Assignment list",
        "table_columns": table_columns,
        "table_row_template": (
            "assignments/components/assignment_rows.html"
        ),
        "table_empty_message": "No assignments found.",
        "table_count_label": "assignments",

        # Sorting state
        "current_sort": sort_field,
        "sort_descending": sort_descending,
        "sort_active": sort_active,
        "reset_sort_url": reset_sort_url,

        # Filtering
        "filter_fields_template": (
            "assignments/components/assignment_filters.html"
        ),

        # Pagination
        "pagination_query": pagination_query,
    }

    return render(request, "assignments/assignment_list.html", context)

@it_management_required
@require_POST
def assignment_return_view(request, pk):
    """Return an assigned asset."""

    assignment = get_object_or_404(
        AssetAssignment,
        pk=pk,
    )

    try:
        return_asset(
            assignment=assignment,
            returned_by=request.user,
        )
    except ValidationError as error:
        messages.error(
            request,
            " ".join(error.messages),
        )
    else:
        messages.success(
            request,
            "Equipment has been successfully returned.",
        )

    return redirect("assignments:assignment_list")

@login_required
def assignment_detail_view(request, pk):
    """Display equipment assignment details."""

    assignment = get_object_or_404(
        AssetAssignment.objects.select_related(
            "asset",
            "employee",
            "assigned_by",
            "returned_by",
        ),
        pk=pk,
    )

    return render(
        request,
        "assignments/assignment_detail.html",
        {
            "assignment": assignment,
        },
    )

@login_required
def asset_assignment_history(request, asset_pk):
    """Display an asset's assignment history with date filtering."""

    asset = get_object_or_404(Asset, pk=asset_pk)

    filter_form = AssetAssignmentHistoryFilterForm(
        request.GET or None,
    )

    assignments = (
        AssetAssignment.objects
        .filter(asset=asset)
        .select_related("employee", "assigned_by", "returned_by")
    )

    # Apply date filters
    if filter_form.is_valid():
        date_from = filter_form.cleaned_data.get("date_from")
        date_to = filter_form.cleaned_data.get("date_to")

        if date_from:
            assignments = assignments.filter(
                assigned_at__date__gte=date_from,
            )

        if date_to:
            assignments = assignments.filter(
                assigned_at__date__lte=date_to,
            )

    # Configure sorting options
    sort_options = {
        "employee": ("employee__last_name", "employee__first_name"),
        "assigned_at": ("assigned_at",),
        "returned_at": ("returned_at",),
        "status": ("returned_at",),
    }

    sort_active = "sort" in request.GET
    sort_parameter = request.GET.get("sort", "-assigned_at")

    sort_descending = sort_parameter.startswith("-")
    sort_field = sort_parameter.lstrip("-")

    if sort_field not in sort_options:
        sort_field = "assigned_at"
        sort_descending = True

    order_by_fields = sort_options[sort_field]

    if sort_descending:
        order_by_fields = tuple(
            f"-{field}" for field in order_by_fields
        )

    assignments = assignments.order_by(*order_by_fields)

    # Configure table columns
    table_columns = [
        {
            "label": "Employee",
            "sort_key": "employee",
            "sortable": True,
            "width": "25%",
        },
        {
            "label": "Assigned date",
            "sort_key": "assigned_at",
            "sortable": True,
            "width": "20%",
        },
        {
            "label": "Returned date",
            "sort_key": "returned_at",
            "sortable": True,
            "width": "20%",
        },
        {
            "label": "Status",
            "sort_key": "status",
            "sortable": True,
            "width": "15%",
        },
        {
            "label": "Actions",
            "sortable": False,
            "width": "110px",
            "center": True,
        },
    ]

    # Generate sorting URLs while preserving active filters
    for column in table_columns:
        if column["sortable"]:
            query_params = request.GET.copy()
            query_params.pop("page", None)

            column_sort = column["sort_key"]

            if column_sort == sort_field and not sort_descending:
                query_params["sort"] = f"-{column_sort}"
            else:
                query_params["sort"] = column_sort

            column["sort_url"] = f"?{query_params.urlencode()}"

    # Generate sorting reset URL
    reset_params = request.GET.copy()
    reset_params.pop("sort", None)
    reset_params.pop("page", None)

    reset_sort_url = f"?{reset_params.urlencode()}"

    # Paginate results
    paginator = Paginator(assignments, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    pagination_params = request.GET.copy()
    pagination_params.pop("page", None)

    pagination_query = pagination_params.urlencode()

    context = {
        "asset": asset,
        "filter_form": filter_form,
        "page_obj": page_obj,

        # Page header configuration
        "page_title": f"Assignment History: {asset.asset_tag}",
        "page_description": (
            f"{asset.manufacturer or ''} {asset.model or ''}".strip()
        ),
        "page_action_url": reverse(
            "assets:asset_detail",
            args=[asset.pk],
        ),
        "page_action_label": "Back to equipment",

        # Filter configuration
        "filter_fields_template": (
            "assignments/components/"
            "asset_assignment_history_filters.html"
        ),

        # Table configuration
        "table_title": "Assignment history",
        "table_columns": table_columns,
        "table_row_template": (
            "assignments/components/"
            "asset_assignment_history_rows.html"
        ),
        "table_empty_message": "No assignment history found.",
        "table_count_label": "assignments",

        # Sorting state
        "current_sort": sort_field,
        "sort_descending": sort_descending,
        "sort_active": sort_active,
        "reset_sort_url": reset_sort_url,

        # Pagination
        "pagination_query": pagination_query,
    }

    return render(
        request,
        "assignments/asset_assignment_history.html",
        context,
    )

@login_required
def employee_assignment_history(request, employee_pk):
    """Display an employee's assignment history with filtering."""

    employee = get_object_or_404(Employee, pk=employee_pk)

    filter_form = EmployeeAssignmentHistoryFilterForm(
        request.GET or None,
        employee=employee,
    )

    assignments = (
        AssetAssignment.objects
        .filter(employee=employee)
        .select_related("asset", "assigned_by", "returned_by")
    )

    # Apply filters
    if filter_form.is_valid():
        asset = filter_form.cleaned_data.get("asset")
        date_from = filter_form.cleaned_data.get("date_from")
        date_to = filter_form.cleaned_data.get("date_to")

        if asset:
            assignments = assignments.filter(asset=asset)

        if date_from:
            assignments = assignments.filter(
                assigned_at__date__gte=date_from,
            )

        if date_to:
            assignments = assignments.filter(
                assigned_at__date__lte=date_to,
            )

    # Configure sorting options
    sort_options = {
        "asset_tag": ("asset__asset_tag",),
        "equipment": ("asset__manufacturer", "asset__model"),
        "assigned_at": ("assigned_at",),
        "returned_at": ("returned_at",),
        "status": ("returned_at",),
    }

    sort_active = "sort" in request.GET
    sort_parameter = request.GET.get("sort", "-assigned_at")

    sort_descending = sort_parameter.startswith("-")
    sort_field = sort_parameter.lstrip("-")

    if sort_field not in sort_options:
        sort_field = "assigned_at"
        sort_descending = True

    order_by_fields = sort_options[sort_field]

    if sort_descending:
        order_by_fields = tuple(
            f"-{field}" for field in order_by_fields
        )

    assignments = assignments.order_by(*order_by_fields)

    # Configure table columns
    table_columns = [
        {
            "label": "Asset tag",
            "sort_key": "asset_tag",
            "sortable": True,
            "width": "15%",
        },
        {
            "label": "Equipment",
            "sort_key": "equipment",
            "sortable": True,
            "width": "23%",
        },
        {
            "label": "Assigned date",
            "sort_key": "assigned_at",
            "sortable": True,
            "width": "18%",
        },
        {
            "label": "Returned date",
            "sort_key": "returned_at",
            "sortable": True,
            "width": "18%",
        },
        {
            "label": "Status",
            "sort_key": "status",
            "sortable": True,
            "width": "13%",
        },
        {
            "label": "Actions",
            "sortable": False,
            "width": "110px",
            "center": True,
        },
    ]

    # Generate sorting URLs while preserving active filters
    for column in table_columns:
        if column["sortable"]:
            query_params = request.GET.copy()
            query_params.pop("page", None)

            column_sort = column["sort_key"]

            if column_sort == sort_field and not sort_descending:
                query_params["sort"] = f"-{column_sort}"
            else:
                query_params["sort"] = column_sort

            column["sort_url"] = f"?{query_params.urlencode()}"

    # Generate sorting reset URL
    reset_params = request.GET.copy()
    reset_params.pop("sort", None)
    reset_params.pop("page", None)

    reset_sort_url = f"?{reset_params.urlencode()}"

    # Paginate results
    paginator = Paginator(assignments, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    pagination_params = request.GET.copy()
    pagination_params.pop("page", None)

    pagination_query = pagination_params.urlencode()

    context = {
        "employee": employee,
        "filter_form": filter_form,
        "page_obj": page_obj,

        # Page header configuration
        "page_title": (
            f"Assignment History: "
            f"{employee.first_name} {employee.last_name}"
        ),
        "page_description": (
            "Equipment assignments associated with this employee."
        ),
        "page_action_url": reverse(
            "employees:employee_detail",
            args=[employee.pk],
        ),
        "page_action_label": "Back to employee",

        # Filter configuration
        "filter_fields_template": (
            "assignments/components/"
            "employee_assignment_history_filters.html"
        ),

        # Table configuration
        "table_title": "Assignment history",
        "table_columns": table_columns,
        "table_row_template": (
            "assignments/components/"
            "employee_assignment_history_rows.html"
        ),
        "table_empty_message": "No assignment history found.",
        "table_count_label": "assignments",

        # Sorting state
        "current_sort": sort_field,
        "sort_descending": sort_descending,
        "sort_active": sort_active,
        "reset_sort_url": reset_sort_url,

        # Pagination
        "pagination_query": pagination_query,
    }

    return render(
        request,
        "assignments/employee_assignment_history.html",
        context,
    )