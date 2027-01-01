from django import forms
from django.db.models import Exists, OuterRef

from apps.assets.models import Asset
from apps.employees.models import Employee
from apps.assignments.models import AssetAssignment


class AssetAssignmentForm(forms.Form):
    """Form for assigning an asset to an employee."""

    asset = forms.ModelChoiceField(
        queryset=Asset.objects.none(),
        label="Equipment",
        widget=forms.Select(attrs={
            "class": "form-select",
        }),
    )

    employee = forms.ModelChoiceField(
        queryset=Employee.objects.none(),
        label="Employee",
        widget=forms.Select(attrs={
            "class": "form-select",
        }),
    )

    notes = forms.CharField(
        label="Notes",
        required=False,
        widget=forms.Textarea(attrs={
            "class": "form-control",
            "rows": 3,
            "placeholder": "Optional assignment notes",
        }),
    )

    def __init__(self, *args, **kwargs):
        """Initialize the form with available assets and employees."""

        super().__init__(*args, **kwargs)

        active_assignments = AssetAssignment.objects.filter(
            asset=OuterRef("pk"),
            returned_at__isnull=True,
        )

        self.fields["asset"].queryset = (
            Asset.objects
            .filter(status=Asset.Status.ACTIVE)
            .annotate(
                has_active_assignment=Exists(active_assignments)
            )
            .filter(has_active_assignment=False)
            .order_by("asset_tag")
        )

        self.fields["employee"].queryset = (
            Employee.objects
            .filter(is_active=True)
            .order_by("last_name", "first_name")
        )

class AssetAssignmentHistoryFilterForm(forms.Form):
    """Filter an asset's assignment history by assignment date."""

    date_from = forms.DateField(
        required=False,
        label="Assignment date from",
        widget=forms.DateInput(attrs={
            "class": "form-control",
            "type": "date",
        }),
    )

    date_to = forms.DateField(
        required=False,
        label="Assignment date to",
        widget=forms.DateInput(attrs={
            "class": "form-control",
            "type": "date",
        }),
    )

    def clean(self):
        """Validate the selected date range."""

        cleaned_data = super().clean()

        date_from = cleaned_data.get("date_from")
        date_to = cleaned_data.get("date_to")

        if date_from and date_to and date_from > date_to:
            self.add_error(
                "date_to",
                "The end date cannot be earlier than the start date.",
            )

        return cleaned_data

class EmployeeAssignmentHistoryFilterForm(forms.Form):
    """Filter an employee's assignment history."""

    asset = forms.ModelChoiceField(
        queryset=Asset.objects.none(),
        required=False,
        label="Equipment",
        empty_label="All equipment",
        widget=forms.Select(attrs={
            "class": "form-select",
        }),
    )

    date_from = forms.DateField(
        required=False,
        label="Assigned from",
        widget=forms.DateInput(attrs={
            "class": "form-control",
            "type": "date",
        }),
    )

    date_to = forms.DateField(
        required=False,
        label="Assigned to",
        widget=forms.DateInput(attrs={
            "class": "form-control",
            "type": "date",
        }),
    )

    def __init__(self, *args, employee, **kwargs):
        """Initialize available equipment for the selected employee."""

        super().__init__(*args, **kwargs)

        self.fields["asset"].queryset = (
            Asset.objects
            .filter(assignments__employee=employee)
            .distinct()
            .order_by("asset_tag")
        )

    def clean(self):
        """Validate the selected date range."""

        cleaned_data = super().clean()

        date_from = cleaned_data.get("date_from")
        date_to = cleaned_data.get("date_to")

        if date_from and date_to and date_from > date_to:
            self.add_error(
                "date_to",
                "The end date cannot be earlier than the start date.",
            )

        return cleaned_data