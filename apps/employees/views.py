import re
import secrets
import string
import unicodedata

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.urls import reverse

from apps.licenses.panels import license_panel
from core.decorators import admin_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from .forms import EmployeeCreateForm, EmployeeForm, EmployeeGrantAccessForm
from .models import Employee
from apps.assignments.models import AssetAssignment

User = get_user_model()


def _generate_temp_password(length=12):
    alphabet = string.ascii_letters + string.digits + "!@#$%"
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _generate_username(employee):
    """Generate a unique, normalized username like 'jkowalski_42'."""
    def clean(text):
        text = text.replace("ł", "l").replace("Ł", "L")
        text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
        return re.sub(r"[^a-z0-9]", "", text.lower())

    first = clean(employee.first_name)
    last = clean(employee.last_name)

    prefix = f"{first[0]}{last}" if first and last else (last or first or "user")
    return f"{prefix}_{employee.pk}"


@login_required
def employee_list(request):
    """Display a searchable, filterable and paginated employee list."""

    employees = Employee.objects.select_related("it_manager")
    if not request.user.is_it_manager:
        employees = employees.filter(user=request.user)
    managers = User.objects.filter(role=User.Role.IT_MANAGER, is_active=True).order_by("last_name", "username")
    manager = request.GET.get("manager", "") if request.user.is_it_manager else ""
    selected_manager = None
    if manager == "mine":
        employees = employees.filter(it_manager=request.user)
    elif manager == "unassigned":
        employees = employees.filter(it_manager__isnull=True)
    elif manager:
        if manager.isascii() and manager.isdecimal() and len(manager) <= 19 and int(manager) < 2**63:
            selected_manager = get_object_or_404(managers, pk=int(manager))
            employees = employees.filter(it_manager=selected_manager)
        else:
            employees = employees.none()

    # Read filter parameters
    search_query = request.GET.get("search", "").strip()
    department = request.GET.get("department", "").strip()
    status = request.GET.get("status", "").strip()

    # Apply filters
    if search_query:
        employees = employees.filter(
            Q(first_name__icontains=search_query)
            | Q(last_name__icontains=search_query)
            | Q(email__icontains=search_query)
        )

    if department:
        employees = employees.filter(department=department)

    if status == "active":
        employees = employees.filter(is_active=True)
    elif status == "inactive":
        employees = employees.filter(is_active=False)

    # Configure available sorting options
    sort_options = {
        "name": ("last_name", "first_name"),
        "email": "email",
        "position": "position",
        "department": "department",
        "it_manager": ("it_manager__last_name", "it_manager__username"),
        "status": "is_active",
    }

    sort_active = "sort" in request.GET
    sort_parameter = request.GET.get("sort", "name")

    sort_descending = sort_parameter.startswith("-")
    sort_field = sort_parameter.lstrip("-")

    if sort_field not in sort_options:
        sort_field = "name"
        sort_descending = False

    order_by_fields = sort_options[sort_field]

    if isinstance(order_by_fields, str):
        order_by_fields = (order_by_fields,)

    if sort_descending:
        order_by_fields = tuple(
            f"-{field}" for field in order_by_fields
        )

    employees = employees.order_by(*order_by_fields)

    # Configure table columns
    table_columns = [
        {
            "label": "Name",
            "sort_key": "name",
            "sortable": True,
            "width": "18%",
        },
        {
            "label": "Email",
            "sort_key": "email",
            "sortable": True,
            "width": "17%",
        },
        {
            "label": "Position",
            "sort_key": "position",
            "sortable": True,
            "width": "14%",
        },
        {
            "label": "Department",
            "sort_key": "department",
            "sortable": True,
            "width": "13%",
        },
        {
            "label": "IT Manager",
            "sort_key": "it_manager",
            "sortable": True,
            "width": "17%",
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
    paginator = Paginator(employees, 20)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    departments = (
        (Employee.objects.all() if request.user.is_it_manager else Employee.objects.filter(user=request.user))
        .values_list("department", flat=True)
        .distinct()
        .order_by("department")
    )

    pagination_params = request.GET.copy()
    pagination_params.pop("page", None)

    pagination_query = pagination_params.urlencode()

    context = {
        # Module-specific data
        "page_obj": page_obj,
        "departments": departments,
        "managers": managers,
        "selected_manager": manager,
        "search_query": search_query,
        "selected_department": department,
        "selected_status": status,

        # Page header configuration
        "page_title": "My employees" if manager == "mine" else "Employees",
        "page_description": (
            f"IT Manager · {selected_manager.get_full_name() or selected_manager.username} · "
            f"{selected_manager.email or selected_manager.username}"
            if selected_manager else "Company employees"
        ),
        "page_action_url": (
            reverse("employees:employee_create")
            if request.user.is_admin else None
        ),
        "page_action_label": "Add Employee",

        # Table configuration
        "table_title": "Employee list",
        "table_columns": table_columns,
        "table_row_template": "employees/components/employee_rows.html",
        "table_empty_message": "No employees found.",
        "table_count_label": "employees",

        # Sorting state
        "current_sort": sort_field,
        "sort_descending": sort_descending,
        "sort_active": sort_active,
        "reset_sort_url": reset_sort_url,

        # Filtering
        "filter_fields_template": "employees/components/employee_filters.html",

        # Pagination
        "pagination_query": pagination_query,
    }

    return render(request, "employees/employee_list.html", context)

@admin_required
def employee_create(request):
    """Handle the creation of a new employee and optionally a linked user account."""

    if request.method == "POST":
        form = EmployeeCreateForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                employee = form.save()  

                if form.cleaned_data.get("create_account"):
                    temp_password = _generate_temp_password()
                    username = _generate_username(employee)

                    user = User.objects.create_user(
                        username=username,
                        email=employee.email or "",
                        first_name=employee.first_name,
                        last_name=employee.last_name,
                        role=form.cleaned_data["role"],
                        password=temp_password,
                        must_change_password=True,
                        temporary_password=temp_password,
                        is_active=employee.is_active,
                    )
                    employee.user = user
                    employee.save(update_fields=["user"])

                    messages.success(
                        request,
                        f"Employee {employee} and user account '{user.username}' created.",
                    )
                    return redirect("accounts:user_temp_password", pk=user.pk)

                messages.success(request, f"Employee {employee} created successfully.")
                return redirect("employees:employee_detail", pk=employee.pk)
    else:
        form = EmployeeCreateForm()

    return render(
        request,
        "employees/employee_form.html",
        {
            "form": form,
            "page_title": "Add employee",
        },
    )

@login_required
def employee_detail(request, pk):
    """Display the employee profile and directly assigned software licenses."""

    profiles = Employee.objects.select_related("user", "it_manager")
    if not request.user.is_it_manager:
        profiles = profiles.filter(user=request.user)
    employee = get_object_or_404(profiles, pk=pk)

    active_assignments = (
        AssetAssignment.objects
        .filter(
            employee=employee,
            returned_at__isnull=True,
        )
        .select_related("asset")
        .order_by("-assigned_at")
    )

    return render(
        request,
        "employees/employee_detail.html",
        {
            "employee": employee,
            "panel": license_panel(request.user, employee),
            "active_assignments": active_assignments,
        }
    )

@admin_required
def employee_edit(request, pk):
    """Handle updating an existing employee and sync linked user account."""

    employee = get_object_or_404(Employee, pk=pk)

    if request.method == "POST":
        form = EmployeeForm(request.POST, instance=employee)

        if form.is_valid():
            with transaction.atomic():
                employee = form.save()

                if employee.user and not employee.user.is_superuser:
                    employee.user.first_name = employee.first_name
                    employee.user.last_name = employee.last_name
                    employee.user.email = employee.email or ""
                    employee.user.is_active = employee.is_active
                    employee.user.save(
                        update_fields=["first_name", "last_name", "email", "is_active"]
                    )
            messages.success(request, f"Employee {employee} updated successfully.")
            return redirect("employees:employee_detail", pk=employee.pk)
    else:
        form = EmployeeForm(instance=employee)

    return render(
        request,
        "employees/employee_form.html",
        {
            "form": form,
            "page_title": "Edit employee",
            "employee": employee,
        },
    )


@admin_required
def employee_grant_access(request, pk):
    """Link an existing unassigned user account or create a new one for an employee."""

    employee = get_object_or_404(Employee, pk=pk)

    if employee.user is not None:
        messages.warning(request, "This employee already has a linked user account.")
        return redirect("employees:employee_detail", pk=employee.pk)

    form = EmployeeGrantAccessForm(request.POST if request.method == "POST" else None)
    form.fields["existing_user"].queryset = form.fields["existing_user"].queryset.exclude(pk=employee.it_manager_id)
    if request.method == "POST":

        if form.is_valid():
            with transaction.atomic():
                existing_user = form.cleaned_data.get("existing_user")

                if existing_user:
                    existing_user.first_name = employee.first_name
                    existing_user.last_name = employee.last_name
                    existing_user.email = employee.email or ""
                    existing_user.is_active = employee.is_active
                    existing_user.save(
                        update_fields=["first_name", "last_name", "email", "is_active"]
                    )

                    employee.user = existing_user
                    employee.save(update_fields=["user"])

                    messages.success(
                        request,
                        f"Existing account '{existing_user.username}' linked to {employee}.",
                    )
                    return redirect("employees:employee_detail", pk=employee.pk)

                temp_password = _generate_temp_password()
                username = _generate_username(employee)

                user = User.objects.create_user(
                    username=username,
                    email=employee.email or "",
                    first_name=employee.first_name,
                    last_name=employee.last_name,
                    role=form.cleaned_data["role"],
                    password=temp_password,
                    must_change_password=True,
                    temporary_password=temp_password,
                    is_active=employee.is_active,
                )
                employee.user = user
                employee.save(update_fields=["user"])

            messages.success(
                request,
                f"System account '{user.username}' granted to {employee}.",
            )
            return redirect("accounts:user_temp_password", pk=user.pk)
    return render(
        request,
        "employees/employee_grant_access.html",
        {
            "form": form,
            "employee": employee,
        },
    )

@admin_required
def employee_delete(request, pk):
    """Handle the deletion of an employee."""

    employee = get_object_or_404(Employee, pk=pk)

    if request.method == "POST":
        employee.delete()
        return redirect("employees:employee_list")

    return render(
        request,
        "employees/employee_confirm_delete.html",
        {
            "employee": employee,
        },
    )
