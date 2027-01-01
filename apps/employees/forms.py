from django import forms
from django.contrib.auth import get_user_model
from .models import Employee

User = get_user_model()


class EmployeeForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        """Only offer active IT managers other than the employee's own account."""
        super().__init__(*args, **kwargs)
        field = self.fields["it_manager"]
        field.queryset = field.queryset.exclude(pk=self.instance.user_id).order_by("last_name", "username")
        field.empty_label = "Unassigned"
        field.label_from_instance = lambda manager: (
            f"{manager.get_full_name()} ({manager.username})" if manager.get_full_name() else manager.username
        )

    class Meta:
        model = Employee
        fields = [
            "first_name",
            "last_name",
            "email",
            "phone",
            "position",
            "department",
            "it_manager",
            "employment_date",
            "is_active",
        ]
        widgets = {
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "phone": forms.TextInput(attrs={"class": "form-control"}),
            "position": forms.TextInput(attrs={"class": "form-control"}),
            "department": forms.TextInput(attrs={"class": "form-control"}),
            "it_manager": forms.Select(attrs={"class": "form-select searchable-select"}),
            "employment_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class EmployeeCreateForm(EmployeeForm):
    create_account = forms.BooleanField(
        required=False,
        label="Create system account for this employee",
        help_text="Automatically generates a temporary password required to be changed on first login.",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )
    role = forms.ChoiceField(
        required=False,
        label="System role",
        choices=[
            choice for choice in User.Role.choices
            if choice[0] != User.Role.SUPERUSER
        ],
        initial=User.Role.EMPLOYEE,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def clean(self):
        cleaned_data = super().clean()
        create_account = cleaned_data.get("create_account")
        role = cleaned_data.get("role")

        if create_account and not role:
            self.add_error("role", "Role is required when creating a system account.")

        return cleaned_data


class EmployeeGrantAccessForm(forms.Form):
    existing_user = forms.ModelChoiceField(
        queryset=User.objects.none(),
        required=False,
        label="Link existing unassigned account (optional)",
        empty_label="— Create a new account automatically —",
        help_text="Select a free account to link it without changing its username, or leave empty to create a new one.",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    role = forms.ChoiceField(
        required=False,
        label="System role (for new account)",
        choices=[
            choice for choice in User.Role.choices
            if choice[0] != User.Role.SUPERUSER
        ],
        initial=User.Role.EMPLOYEE,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["existing_user"].queryset = User.objects.filter(
            employee_profile__isnull=True,
            is_superuser=False,
        ).order_by("username")

        self.fields["existing_user"].widget.attrs.update({
            "class": "form-select searchable-select"
        })

    def clean(self):
        cleaned_data = super().clean()
        existing_user = cleaned_data.get("existing_user")
        role = cleaned_data.get("role")

        if not existing_user and not role:
            self.add_error("role", "Role is required when creating a new account.")

        return cleaned_data
