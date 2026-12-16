from django import forms
from django.contrib.auth.forms import PasswordChangeForm, SetPasswordForm
from django.core.exceptions import ValidationError
from .models import User


ASSIGNABLE_ROLES = [
    (User.Role.ADMIN, User.Role.ADMIN.label),
    (User.Role.IT_MANAGER, User.Role.IT_MANAGER.label),
    (User.Role.EMPLOYEE, User.Role.EMPLOYEE.label),
]

class AdminUserCreationForm(forms.ModelForm):
    """Form allowing Administrators to provision new user accounts without setting a password manually."""
    email = forms.EmailField(required=True, label="Email address")
    first_name = forms.CharField(max_length=150, required=True, label="First name")
    last_name = forms.CharField(max_length=150, required=True, label="Last name")

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'role')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            css_class = 'form-select' if field_name == 'role' else 'form-control'
            field.widget.attrs['class'] = css_class

        self.fields['role'].choices = ASSIGNABLE_ROLES

    def clean_role(self):
        role = self.cleaned_data['role']
        if role == User.Role.SUPERUSER:
            raise ValidationError("Superuser accounts can only be created via the server console.")
        return role

class UserRoleUpdateForm(forms.ModelForm):
    """Form allowing Administrators to update a user's system role safely."""
    class Meta:
        model = User
        fields = ('role',)

    def __init__(self, *args, **kwargs):
        self.request_user = kwargs.pop('request_user', None)
        super().__init__(*args, **kwargs)
        self.fields['role'].widget.attrs['class'] = 'form-select'
        self.fields['role'].choices = ASSIGNABLE_ROLES

    def clean_role(self):
        new_role = self.cleaned_data['role']
        target_user = self.instance

        if new_role == User.Role.SUPERUSER:
            raise ValidationError("Superuser role cannot be assigned through the web interface.")

        if self.request_user and self.request_user == target_user:
            raise ValidationError("You cannot change your own system role.")

        if target_user.is_superuser and not (self.request_user and self.request_user.is_superuser):
            raise ValidationError("Only a superuser can modify another superuser account.")

        if target_user.role == User.Role.ADMIN and new_role != User.Role.ADMIN:
            other_active_admins = User.objects.filter(
                role__in=[User.Role.ADMIN, User.Role.SUPERUSER],
                is_active=True
            ).exclude(pk=target_user.pk).exists()
            if not other_active_admins:
                raise ValidationError("Cannot demote the last active administrator.")

        return new_role

class UserProfileUpdateForm(forms.ModelForm):
    """Form allowing authorized users to edit personal account details."""
    email = forms.EmailField(required=True, label="Email address")
    first_name = forms.CharField(max_length=150, required=True, label="First name")
    last_name = forms.CharField(max_length=150, required=True, label="Last name")

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'


class CustomPasswordChangeForm(PasswordChangeForm):
    """Standard password change form requiring old password, styled with Bootstrap 5."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'


class CustomSetPasswordForm(SetPasswordForm):
    """First-login password setup form without old password requirement, styled with Bootstrap 5."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs['class'] = 'form-control'

