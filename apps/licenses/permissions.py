from apps.employees.models import Employee


def managed_employees(user):
    """Scope employee license choices without limiting the shared inventory."""
    if user.is_admin:
        return Employee.objects.all()
    if user.is_it_manager:
        return user.managed_employees.all()
    return Employee.objects.none()


def can_manage_assignment(user, employee):
    """Keep equipment and office licenses shared until equipment has custodians."""
    return user.is_admin or (
        user.is_it_manager and (employee is None or employee.it_manager_id == user.pk)
    )
