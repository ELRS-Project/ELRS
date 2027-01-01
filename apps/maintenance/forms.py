from django import forms

from apps.assets.models import Asset
from apps.maintenance.models import MaintenanceRecord

class MaintenanceRecordForm(forms.ModelForm):
    """Form for creating a maintenance record."""

    class Meta:
        model = MaintenanceRecord
        fields = [
            "asset",
            "title",
            "description",
            "maintenance_type",
            "performed_by",
            "cost",
        ]
        widgets = {
            "description": forms.Textarea(
                attrs={"rows": 4}
            ),
            "cost": forms.NumberInput(
                attrs={"step": "0.01", "min": "0"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field_name, field in self.fields.items():
            if isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
            elif isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"

        self.fields["asset"].queryset = Asset.objects.filter(
            status=Asset.Status.ACTIVE
        ).order_by("asset_tag")

    def clean_cost(self):
        cost = self.cleaned_data.get("cost")

        if cost is not None and cost < 0:
            raise forms.ValidationError(
                "Cost cannot be negative."
            )

        return cost

class MaintenanceHistoryFilterForm(forms.Form):
    """Form for filtering maintenance history."""

    maintenance_type = forms.ChoiceField(
        required=False,
        choices=[
            ("", "All types"),
            *MaintenanceRecord.MaintenanceType.choices,
        ],
    )

    status = forms.ChoiceField(
        required=False,
        choices=[
            ("", "All statuses"),
            *MaintenanceRecord.Status.choices,
        ],
    )

    date_from = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    date_to = forms.DateField(
        required=False,
        widget=forms.DateInput(attrs={"type": "date"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field_name, field in self.fields.items():
            if isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
            elif isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"

    def clean(self):
        cleaned_data = super().clean()

        date_from = cleaned_data.get("date_from")
        date_to = cleaned_data.get("date_to")

        if date_from and date_to and date_from > date_to:
            raise forms.ValidationError(
                "The start date cannot be later than the end date."
            )

        return cleaned_data
