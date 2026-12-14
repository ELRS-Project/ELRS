from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse


class ForcePasswordChangeMiddleware:
    """Redirect authenticated users with must_change_password=True to the password change page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated and getattr(request.user, 'must_change_password', False):
            allowed_paths = {
                reverse('accounts:password_change'),
                reverse('accounts:logout'),
            }
            if request.path not in allowed_paths and not request.path.startswith('/static/'):
                            return redirect('accounts:password_change')

        return self.get_response(request)