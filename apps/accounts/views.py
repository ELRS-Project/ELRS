import secrets
import string

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, TemplateView, ListView, UpdateView
from django.db.models import Case, IntegerField, Q, Value, When

from .forms import (
    AdminUserCreationForm,
    CustomPasswordChangeForm,
    CustomSetPasswordForm,
    UserProfileUpdateForm,
    UserRoleUpdateForm,
)
from .models import User
from .permissions import AdminRequiredMixin


def generate_temporary_password(length: int = 12) -> str:
    """Generate a cryptographically secure password meeting system complexity rules."""
    upper = secrets.choice(string.ascii_uppercase)
    lower = secrets.choice(string.ascii_lowercase)
    digit = secrets.choice(string.digits)
    special = secrets.choice("!@#$%^&*")
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
    rest = [secrets.choice(alphabet) for _ in range(length - 4)]
    chars = list(upper + lower + digit + special) + rest
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


class CustomLoginView(LoginView):
    """Handle user authentication using a custom Bootstrap template."""
    template_name = 'authentication/login.html'
    redirect_authenticated_user = True


class CustomLogoutView(LogoutView):
    """Log out the user via POST request and redirect to the login page."""
    next_page = reverse_lazy('accounts:login')


class DashboardView(LoginRequiredMixin, TemplateView):
    """Render the main system dashboard for authenticated users."""
    template_name = 'dashboard/dashboard.html'


class CustomPasswordChangeView(LoginRequiredMixin, PasswordChangeView):
    """
    Allow authenticated users to change their password.
    Skips old_password verification when must_change_password is active.
    """
    template_name = 'authentication/password_change.html'
    success_url = reverse_lazy('accounts:dashboard')

    def get_form_class(self):
        if self.request.user.must_change_password:
            return CustomSetPasswordForm
        return CustomPasswordChangeForm

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.request.user.must_change_password or self.request.user.temporary_password:
            self.request.user.must_change_password = False
            self.request.user.temporary_password = None
            self.request.user.save(update_fields=['must_change_password', 'temporary_password'])
            messages.success(
                self.request,
                "Your password has been set. You now have full access to the system."
            )
        else:
            messages.success(self.request, "Your password has been changed successfully.")
        return response


class UserListView(AdminRequiredMixin, ListView):
    """Display a filterable and sortable list of system users with superusers pinned at the top."""
    model = User
    template_name = 'accounts/user_list.html'
    context_object_name = 'users'

    def get_queryset(self):
        queryset = super().get_queryset()

        search_query = self.request.GET.get('q', '').strip()
        role_filter = self.request.GET.get('role', '').strip()
        status_filter = self.request.GET.get('status', '').strip()
        sort_by = self.request.GET.get('sort', 'username').strip()

        if search_query:
            queryset = queryset.filter(
                Q(username__icontains=search_query)
                | Q(first_name__icontains=search_query)
                | Q(last_name__icontains=search_query)
                | Q(email__icontains=search_query)
            )

        if role_filter in dict(User.Role.choices):
            queryset = queryset.filter(role=role_filter)

        if status_filter == 'active':
            queryset = queryset.filter(is_active=True)
        elif status_filter == 'inactive':
            queryset = queryset.filter(is_active=False)
        elif status_filter == 'temp_password':
            queryset = queryset.filter(must_change_password=True)

        role_order = Case(
            When(role=User.Role.SUPERUSER, then=Value(0)),
            When(role=User.Role.ADMIN, then=Value(1)),
            When(role=User.Role.IT_MANAGER, then=Value(2)),
            When(role=User.Role.EMPLOYEE, then=Value(3)),
            default=Value(4),
            output_field=IntegerField(),
        )

        sort_mapping = {
            'username': ('-is_superuser', 'username'),
            'username_desc': ('-is_superuser', '-username'),
            'role': ('-is_superuser', role_order, 'username'),
            'status': ('-is_superuser', '-is_active', '-must_change_password', 'username'),
            'newest': ('-is_superuser', '-date_joined'),
        }

        order_fields = sort_mapping.get(sort_by, ('-is_superuser', 'username'))
        return queryset.order_by(*order_fields)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['role_choices'] = User.Role.choices
        context['search_query'] = self.request.GET.get('search', '').strip()
        context['selected_role'] = self.request.GET.get('role', '').strip()
        context['selected_status'] = self.request.GET.get('status', '').strip()
        context['selected_sort'] = self.request.GET.get('sort', 'username').strip()
        return context

class UserCreateView(AdminRequiredMixin, CreateView):
    """Allow Administrators to create new user accounts with a random temporary password."""
    model = User
    form_class = AdminUserCreationForm
    template_name = 'accounts/user_form.html'
    success_url = reverse_lazy('accounts:user_list')

    def form_valid(self, form):
        user = form.save(commit=False)
        temp_password = generate_temporary_password()
        user.set_password(temp_password)
        user.must_change_password = True
        user.temporary_password = temp_password
        user.save()

        messages.success(
            self.request,
            f"User '{user.username}' created. Temporary password: {temp_password}"
        )
        return super().form_valid(form)

class UserShowTempPasswordView(AdminRequiredMixin, View):
    """Re-display the active temporary password for a user who has not yet changed it."""
    def get(self, request, pk):
        target_user = get_object_or_404(User, pk=pk)
        if target_user.must_change_password and target_user.temporary_password:
            messages.info(
                request,
                f"Active temporary password for '{target_user.username}': {target_user.temporary_password}"
            )
        else:
            messages.warning(
                request,
                f"User '{target_user.username}' has already set their own password."
            )
        return redirect('accounts:user_list')


class UserResetPasswordView(AdminRequiredMixin, View):
    """Generate a new temporary password for an existing user and force change on next login."""
    def post(self, request, pk):
        target_user = get_object_or_404(User, pk=pk)

        if target_user == request.user:
            messages.error(request, "You cannot reset your own password here. Use 'Change Password' instead.")
            return redirect('accounts:user_list')

        if target_user.is_superuser and not request.user.is_superuser:
            messages.error(request, "Only a superuser can reset another superuser's password.")
            return redirect('accounts:user_list')

        temp_password = generate_temporary_password()
        target_user.set_password(temp_password)
        target_user.must_change_password = True
        target_user.temporary_password = temp_password
        target_user.save(update_fields=['password', 'must_change_password', 'temporary_password'])

        messages.success(
            request,
            f"Password reset for '{target_user.username}'. New temporary password: {temp_password}"
        )
        return redirect('accounts:user_list')


class UserRoleUpdateView(AdminRequiredMixin, SuccessMessageMixin, UpdateView):
    """Allow Administrators to update another user's role."""
    model = User
    form_class = UserRoleUpdateForm
    template_name = 'accounts/user_role_form.html'
    context_object_name = 'target_user'
    success_url = reverse_lazy('accounts:user_list')
    success_message = "User role has been updated successfully."

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['request_user'] = self.request.user
        return kwargs


class UserToggleActiveView(AdminRequiredMixin, View):
    """
    Safely activate or deactivate (soft-delete) a user account
    instead of permanently deleting database records.
    """
    def post(self, request, pk):
        target_user = get_object_or_404(User, pk=pk)

        if target_user == request.user:
            messages.error(request, "You cannot deactivate your own account.")
            return redirect('accounts:user_list')

        if target_user.is_superuser and not request.user.is_superuser:
            messages.error(request, "Only a superuser can deactivate another superuser account.")
            return redirect('accounts:user_list')

        if target_user.is_active and target_user.role == User.Role.ADMIN:
            other_active_admins = User.objects.filter(
                role=User.Role.ADMIN,
                is_active=True
            ).exclude(pk=target_user.pk).exists()
            if not other_active_admins:
                messages.error(request, "Cannot deactivate the last active administrator.")
                return redirect('accounts:user_list')

        target_user.is_active = not target_user.is_active
        target_user.save(update_fields=['is_active'])

        status_label = "activated" if target_user.is_active else "deactivated"
        messages.success(request, f"User '{target_user.username}' has been {status_label}.")
        return redirect('accounts:user_list')

class UserUpdateView(AdminRequiredMixin, SuccessMessageMixin, UpdateView):
    """
    Allow Superusers to edit any user's personal details, and Administrators
    to edit their own profile as well as IT Manager and Employee accounts.
    """
    model = User
    form_class = UserProfileUpdateForm
    template_name = 'accounts/user_edit_form.html'
    context_object_name = 'target_user'
    success_url = reverse_lazy('accounts:user_list')
    success_message = "User details have been updated successfully."

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            target_user = self.get_object()
            if not request.user.can_edit_user(target_user):
                raise PermissionDenied("You do not have permission to edit this user's personal details.")
        return super().dispatch(request, *args, **kwargs)   