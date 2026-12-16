from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def it_management_required(view_func):
    """Restrict access to administrators and IT managers."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_it_manager:
            raise PermissionDenied

        return view_func(request, *args, **kwargs)

    return wrapper

def admin_required(view_func):
    """Restrict access to administrators."""

    @login_required
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin:
            raise PermissionDenied

        return view_func(request, *args, **kwargs)

    return wrapper