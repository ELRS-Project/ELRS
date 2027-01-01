from datetime import timedelta

from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.core.paginator import Paginator
from django.db.models import Q
from django.contrib import messages
from django.db.models import ProtectedError
from django.contrib.auth.decorators import login_required
from django.urls import reverse

from apps.licenses.panels import license_panel
from .forms import AssetCategoryForm, AssetForm

from .models import AssetCategory, Asset
from apps.assignments.models import AssetAssignment

from core.decorators import it_management_required
from ..maintenance.models import MaintenanceRecord


@login_required
def category_list(request):
    """Display asset categories in a hierarchical structure."""

    categories = list(
        AssetCategory.objects
        .all()
        .order_by("name")
    )

    categories_by_parent = {}

    for category in categories:
        categories_by_parent.setdefault(category.parent_id, []).append(category)

    def build_tree(parent_id=None):
        """Recursively build the category hierarchy."""

        result = []

        for category in categories_by_parent.get(parent_id, []):
            result.append({
                "category": category,
                "children": build_tree(category.pk),
            })

        return result

    category_tree = build_tree()

    return render(
        request,
        "assets/category_list.html",
        {"category_tree": category_tree}
    )

@it_management_required
def category_create(request):
    """Handle the creation of a new asset category."""

    parent_id = request.GET.get("parent")
    parent_category = None

    if parent_id:
        parent_category = get_object_or_404(
            AssetCategory,
            pk=parent_id,
        )

    if request.method == "POST":
        form = AssetCategoryForm(request.POST)

        if form.is_valid():
            form.save()
            return redirect("assets:category_list")
    else:
        form = AssetCategoryForm(
            initial={"parent": parent_category}
        )

    return render(
        request,
        "assets/category_form.html",
        {
            "form": form,
            "page_title": "Add category",
        }
    )

@it_management_required
def category_edit(request, pk):
    """Handle updating an existing asset category."""

    category = get_object_or_404(AssetCategory, pk=pk)

    if request.method == "POST":
        form = AssetCategoryForm(request.POST, instance=category)

        if form.is_valid():
            form.save()
            return redirect("assets:category_list")
    else:
        form = AssetCategoryForm(instance=category)

    return render(
        request,
        "assets/category_form.html",
        {
            "form": form,
            "page_title": "Edit category",
            "category": category,
        }
    )

@it_management_required
def category_delete(request, pk):
    """Handle the deletion of an asset category."""

    category = get_object_or_404(AssetCategory, pk=pk)

    if request.method == "POST":
        if category.children.exists() or category.assets.exists():
            return render(
                request,
                "assets/category_confirm_delete.html",
                {
                    "category": category,
                    "cannot_delete": True,
                }
            )

        category.delete()
        return redirect("assets:category_list")

    return render(
        request,
        "assets/category_confirm_delete.html",
        {"category": category}
    )

def get_category_descendant_ids(category):
    """Return the IDs of a category and all its descendants."""

    category_ids = [category.pk]

    children = AssetCategory.objects.filter(
        parent_id=category.pk
    ).values_list("pk", flat=True)

    for child_id in children:
        child = AssetCategory.objects.get(pk=child_id)
        category_ids.extend(get_category_descendant_ids(child))

    return category_ids

@login_required
def asset_list(request):
    """Display and filter the list of assets."""

    assets = Asset.objects.select_related("category").all()

    # Read filter parameters
    search_query = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "")
    status = request.GET.get("status", "")
    review = request.GET.get("review", "")
    if review == "serial":
        assets = assets.filter(Q(serial_number__isnull=True) | Q(serial_number=""))
    elif review == "warranty":
        today = timezone.localdate()
        assets = assets.filter(warranty_end_date__range=(today, today + timedelta(days=30)))

    # Apply filters
    if search_query:
        assets = assets.filter(
            Q(asset_tag__icontains=search_query)
            | Q(manufacturer__icontains=search_query)
            | Q(model__icontains=search_query)
            | Q(serial_number__icontains=search_query)
        )

    if category_id:
        selected_category_obj = AssetCategory.objects.filter(
            pk=category_id
        ).first()

        if selected_category_obj:
            category_ids = get_category_descendant_ids(
                selected_category_obj
            )
            assets = assets.filter(category_id__in=category_ids)
        else:
            assets = assets.none()

    if status:
        assets = assets.filter(status=status)

    # Configure available sorting options
    sort_options = {
        "asset_tag": "asset_tag",
        "manufacturer": "manufacturer",
        "model": "model",
        "category": "category__name",
        "status": "status",
        "serial_number": "serial_number",
        "purchase_date": "purchase_date",
    }

    sort_active = "sort" in request.GET
    sort_parameter = request.GET.get("sort", "asset_tag")

    sort_descending = sort_parameter.startswith("-")
    sort_field = sort_parameter.lstrip("-")

    if sort_field not in sort_options:
        sort_field = "asset_tag"
        sort_descending = False

    order_by_field = sort_options[sort_field]

    if sort_descending:
        order_by_field = f"-{order_by_field}"

    assets = assets.order_by(order_by_field)

    # Configure table columns
    table_columns = [
        {
            "label": "Asset tag",
            "sort_key": "asset_tag",
            "sortable": True,
            "width": "13%",
        },
        {
            "label": "Category",
            "sort_key": "category",
            "sortable": True,
            "width": "16%",
        },
        {
            "label": "Manufacturer",
            "sort_key": "manufacturer",
            "sortable": True,
            "width": "14%",
        },
        {
            "label": "Model",
            "sort_key": "model",
            "sortable": True,
            "width": "14%",
        },
        {
            "label": "Serial number",
            "sort_key": "serial_number",
            "sortable": True,
            "width": "15%",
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
    paginator = Paginator(assets, 20)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    categories = AssetCategory.objects.all().order_by("name")

    # Generate pagination query parameters
    pagination_params = request.GET.copy()
    pagination_params.pop("page", None)

    pagination_query = pagination_params.urlencode()

    context = {
        # Module-specific data
        "page_obj": page_obj,
        "categories": categories,
        "search_query": search_query,
        "selected_category": category_id,
        "selected_review": review,
        "selected_status": status,
        "status_choices": Asset.Status.choices,

        # Page header configuration
        "page_title": "Equipment",
        "page_description": "Manage company equipment and hardware assets.",
        "page_action_url": (
            reverse("assets:asset_create")
            if request.user.is_it_manager else None
        ),
        "page_action_label": "Add Equipment",

        # Table configuration
        "table_title": "Asset list",
        "table_columns": table_columns,
        "table_row_template": "assets/components/asset_rows.html",
        "table_empty_message": "No assets found.",
        "table_count_label": "assets",

        # Sorting state
        "current_sort": sort_field,
        "sort_descending": sort_descending,
        "sort_active": sort_active,
        "reset_sort_url": reset_sort_url,

        # Filtering
        "filter_fields_template": "assets/components/asset_filters.html",

        # Pagination
        "pagination_query": pagination_query,
    }

    return render(request, "assets/asset_list.html", context)

@it_management_required
def asset_create(request):
    """Handle the creation of a new asset."""
    if request.method == "POST":
        form = AssetForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("assets:asset_list")
    else:
        form = AssetForm()

    return render(
        request,
        "assets/asset_form.html",
        {
            "form": form,
            "page_title": "Add equipment",
        },
    )

@login_required
def asset_detail(request, pk):
    """Display equipment details and directly assigned software licenses."""
    asset = get_object_or_404(
        Asset.objects.select_related("category"),
        pk=pk,
    )

    active_assignment = (
        AssetAssignment.objects
        .filter(
            asset=asset,
            returned_at__isnull=True,
        )
        .select_related("employee")
        .first()
    )

    maintenance_records = (
        MaintenanceRecord.objects
        .filter(asset=asset)
        .select_related("created_by")
        .order_by("-reported_at")
    )

    return render(
        request,
        "assets/asset_detail.html",
        {
            "asset": asset,
            "panel": license_panel(request.user, asset),
            "active_assignment": active_assignment,
            "maintenance_records": maintenance_records,
        }
    )

@it_management_required
def asset_edit(request, pk):
    """Handle updating an existing asset."""
    asset = get_object_or_404(Asset, pk=pk)

    if request.method == "POST":
        form = AssetForm(request.POST, instance=asset)
        if form.is_valid():
            form.save()
            return redirect("assets:asset_detail", pk=asset.pk)
    else:
        form = AssetForm(instance=asset)

    return render(
        request,
        "assets/asset_form.html",
        {
            "form": form,
            "page_title": "Edit equipment",
            "asset": asset,
        },
    )

@it_management_required
def asset_delete(request, pk):
    """Handle the deletion of an asset."""
    asset = get_object_or_404(Asset, pk=pk)

    if request.method == "POST":
        try:
            asset.delete()
            messages.success(request, "Equipment has been deleted successfully.")
            return redirect("assets:asset_list")
        except ProtectedError:
            messages.error(
                request,
                "This equipment cannot be deleted because it has related records."
            )
            return redirect("assets:asset_detail", pk=asset.pk)

    return render(
        request,
        "assets/asset_confirm_delete.html",
        {"asset": asset},
    )

@login_required
def asset_history(request, pk):
    """Display the complete chronological history of an asset."""

    asset = get_object_or_404(Asset, pk=pk)

    assignments = (
        AssetAssignment.objects
        .filter(asset=asset)
        .select_related("employee", "assigned_by", "returned_by")
    )

    maintenance_records = (
        MaintenanceRecord.objects
        .filter(asset=asset)
        .select_related("created_by")
    )

    history_items = []

    for assignment in assignments:
        history_items.append({
            "event_type": "Assignment",
            "title": (
                f"{assignment.employee.first_name} "
                f"{assignment.employee.last_name}"
            ),
            "date": assignment.assigned_at,
            "end_date": assignment.returned_at,
            "status": (
                "Returned" if assignment.returned_at else "Assigned"
            ),
            "url": reverse(
                "assignments:assignment_detail",
                args=[assignment.pk],
            ),
        })

    for record in maintenance_records:
        history_items.append({
            "event_type": "Maintenance",
            "title": record.title,
            "date": record.reported_at,
            "end_date": record.completed_at,
            "status": record.get_status_display(),
            "url": reverse(
                "maintenance:maintenance_detail",
                args=[record.pk],
            ),
        })

    history_items.sort(
        key=lambda item: item["date"],
        reverse=True,
    )

    return render(
        request,
        "assets/asset_history.html",
        {
            "asset": asset,
            "history_items": history_items,
        },
    )
