from django.core.paginator import Paginator
from django.db.models import Q
from django.urls import reverse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render, get_object_or_404
from django.views.decorators.http import require_POST

from apps.assets.models import Asset
from core.decorators import it_management_required
from apps.maintenance.forms import MaintenanceRecordForm
from apps.maintenance.services import create_maintenance_record, start_maintenance, complete_maintenance

from apps.maintenance.forms import MaintenanceHistoryFilterForm
from apps.maintenance.models import MaintenanceRecord

@it_management_required
def maintenance_create_view(request):
    """Create a maintenance record."""

    if request.method == "POST":
        form = MaintenanceRecordForm(request.POST)

        if form.is_valid():
            try:
                create_maintenance_record(
                    asset=form.cleaned_data["asset"],
                    title=form.cleaned_data["title"],
                    description=form.cleaned_data["description"],
                    maintenance_type=form.cleaned_data["maintenance_type"],
                    created_by=request.user,
                    performed_by=form.cleaned_data["performed_by"],
                    cost=form.cleaned_data["cost"],
                )
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(
                    request,
                    "Maintenance record has been successfully created.",
                )
                return redirect("maintenance:maintenance_create")

    else:
        form = MaintenanceRecordForm(
            initial={
                "asset": request.GET.get("asset"),
            }
        )

    return render(
        request,
        "maintenance/maintenance_form.html",
        {
            "form": form,
            "page_title": "Create maintenance record",
        },
    )

@login_required
def maintenance_list(request):
    """Display and filter maintenance records."""

    records = MaintenanceRecord.objects.select_related(
        "asset",
        "created_by",
    ).all()

    # Initialize filters
    filter_form = MaintenanceHistoryFilterForm(request.GET)

    search_query = request.GET.get("q", "").strip()

    if filter_form.is_valid():
        maintenance_type = filter_form.cleaned_data["maintenance_type"]
        status = filter_form.cleaned_data["status"]
        date_from = filter_form.cleaned_data["date_from"]
        date_to = filter_form.cleaned_data["date_to"]

        if maintenance_type:
            records = records.filter(
                maintenance_type=maintenance_type
            )

        if status:
            records = records.filter(status=status)

        if date_from:
            records = records.filter(
                reported_at__date__gte=date_from
            )

        if date_to:
            records = records.filter(
                reported_at__date__lte=date_to
            )

    else:
        maintenance_type = ""
        status = ""
        date_from = None
        date_to = None

    # Apply search filter
    if search_query:
        records = records.filter(
            Q(asset__asset_tag__icontains=search_query)
            | Q(asset__manufacturer__icontains=search_query)
            | Q(asset__model__icontains=search_query)
            | Q(title__icontains=search_query)
        )

    # Configure available sorting options
    sort_options = {
        "asset_tag": ("asset__asset_tag",),
        "title": ("title",),
        "type": ("maintenance_type",),
        "status": ("status",),
        "reported_at": ("reported_at",),
        "started_at": ("started_at",),
        "completed_at": ("completed_at",),
    }

    sort_active = "sort" in request.GET
    sort_parameter = request.GET.get("sort", "-reported_at")

    sort_descending = sort_parameter.startswith("-")
    sort_field = sort_parameter.lstrip("-")

    if sort_field not in sort_options:
        sort_field = "reported_at"
        sort_descending = True

    order_by_fields = sort_options[sort_field]

    if sort_descending:
        order_by_fields = tuple(
            f"-{field}" for field in order_by_fields
        )

    records = records.order_by(*order_by_fields)

    # Configure table columns
    table_columns = [
        {
            "label": "Asset tag",
            "sort_key": "asset_tag",
            "sortable": True,
            "width": "13%",
        },
        {
            "label": "Title",
            "sort_key": "title",
            "sortable": True,
            "width": "19%",
        },
        {
            "label": "Type",
            "sort_key": "type",
            "sortable": True,
            "width": "13%",
        },
        {
            "label": "Status",
            "sort_key": "status",
            "sortable": True,
            "width": "13%",
        },
        {
            "label": "Reported date",
            "sort_key": "reported_at",
            "sortable": True,
            "width": "14%",
        },
        {
            "label": "Started date",
            "sort_key": "started_at",
            "sortable": True,
            "width": "14%",
        },
        {
            "label": "Completed date",
            "sort_key": "completed_at",
            "sortable": True,
            "width": "14%",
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
    paginator = Paginator(records, 20)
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
        "filter_form": filter_form,
        "selected_maintenance_type": maintenance_type,
        "selected_status": status,
        "date_from": date_from,
        "date_to": date_to,

        # Page header configuration
        "page_title": "Maintenance",
        "page_description": "Manage equipment maintenance and repair records.",
        "page_action_url": (
            reverse("maintenance:maintenance_create")
            if request.user.is_it_manager else None
        ),
        "page_action_label": "Create maintenance record",

        # Table configuration
        "table_title": "Maintenance records",
        "table_columns": table_columns,
        "table_row_template": (
            "maintenance/components/maintenance_rows.html"
        ),
        "table_empty_message": "No maintenance records found.",
        "table_count_label": "records",

        # Sorting state
        "current_sort": sort_field,
        "sort_descending": sort_descending,
        "sort_active": sort_active,
        "reset_sort_url": reset_sort_url,

        # Filtering
        "filter_fields_template": (
            "maintenance/components/maintenance_filters.html"
        ),

        # Pagination
        "pagination_query": pagination_query,
    }

    return render(
        request,
        "maintenance/maintenance_list.html",
        context,
    )

@login_required
def maintenance_detail_view(request, pk):
    """Display maintenance record details."""

    record = get_object_or_404(
        MaintenanceRecord.objects.select_related(
            "asset",
            "created_by",
        ),
        pk=pk,
    )

    return render(
        request,
        "maintenance/maintenance_detail.html",
        {
            "record": record,
        },
    )


@it_management_required
@require_POST
def maintenance_start_view(request, pk):
    """Start a maintenance record."""

    record = get_object_or_404(
        MaintenanceRecord,
        pk=pk,
    )

    try:
        start_maintenance(record=record)
    except ValidationError as error:
        messages.error(request, error.message)
    else:
        messages.success(
            request,
            "Maintenance work has been started.",
        )

    return redirect(
        "maintenance:maintenance_detail",
        pk=pk,
    )


@it_management_required
@require_POST
def maintenance_complete_view(request, pk):
    """Complete a maintenance record."""

    record = get_object_or_404(
        MaintenanceRecord,
        pk=pk,
    )

    try:
        complete_maintenance(record=record)
    except ValidationError as error:
        messages.error(request, error.message)
    else:
        messages.success(
            request,
            "Maintenance work has been completed.",
        )

    return redirect(
        "maintenance:maintenance_detail",
        pk=pk,
    )

@login_required
def asset_maintenance_history(request, asset_pk):
    """Display maintenance history for a specific asset."""

    asset = get_object_or_404(Asset, pk=asset_pk)

    filter_form = MaintenanceHistoryFilterForm(request.GET or None)

    maintenance_records = (
        MaintenanceRecord.objects
        .filter(asset=asset)
        .select_related("created_by")
    )

    search_query = request.GET.get("q", "").strip()

    if search_query:
        maintenance_records = maintenance_records.filter(
            Q(title__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(performed_by__icontains=search_query)
        )

    if filter_form.is_valid():
        maintenance_type = filter_form.cleaned_data["maintenance_type"]
        status = filter_form.cleaned_data["status"]
        date_from = filter_form.cleaned_data["date_from"]
        date_to = filter_form.cleaned_data["date_to"]

        if maintenance_type:
            maintenance_records = maintenance_records.filter(
                maintenance_type=maintenance_type
            )

        if status:
            maintenance_records = maintenance_records.filter(
                status=status
            )

        if date_from:
            maintenance_records = maintenance_records.filter(
                reported_at__date__gte=date_from
            )

        if date_to:
            maintenance_records = maintenance_records.filter(
                reported_at__date__lte=date_to
            )

    maintenance_records = maintenance_records.order_by("-reported_at")

    paginator = Paginator(maintenance_records, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "maintenance/asset_maintenance_history.html",
        {
            "asset": asset,
            "filter_form": filter_form,
            "maintenance_records": maintenance_records,
            "page_obj": page_obj,
            "page_title": "Maintenance history",
            "page_description": (
                f"Maintenance records for {asset.asset_tag}."
            ),
            "page_action_url": reverse(
                "maintenance:maintenance_create"
            ) + f"?asset={asset.pk}",
            "page_action_label": "Create maintenance record",
            "filter_fields_template": (
                "maintenance/components/asset_maintenance_history_filters.html"
            ),
            "table_row_template": (
                "maintenance/components/asset_maintenance_history_rows.html"
            ),
            "table_title": "Maintenance records",
            "table_count_label": "records",
            "table_columns": [
                {"label": "Title"},
                {"label": "Type"},
                {"label": "Status"},
                {"label": "Reported date"},
                {"label": "Completed date"},
                {"label": "Actions"},
            ],
            "sort_active": False,
        },
    )