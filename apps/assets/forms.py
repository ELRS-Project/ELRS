
from django import forms

from .models import Asset, AssetCategory


class AssetCategoryForm(forms.ModelForm):
    """Form for creating and updating asset categories."""

    class Meta:
        model = AssetCategory
        fields = [
            "name",
            "parent",
            "description",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        """Initialize the form and configure available parent categories."""

        super().__init__(*args, **kwargs)

        if self.instance.pk:
            excluded_ids = {self.instance.pk}
            pending_ids = [self.instance.pk]

            while pending_ids:
                current_id = pending_ids.pop()

                children_ids = list(
                    AssetCategory.objects
                    .filter(parent_id=current_id)
                    .values_list("id", flat=True)
                )

                excluded_ids.update(children_ids)
                pending_ids.extend(children_ids)

            self.fields["parent"].queryset = (
                AssetCategory.objects
                .exclude(pk__in=excluded_ids)
                .order_by("name")
            )
        else:
            self.fields["parent"].queryset = (
                AssetCategory.objects.order_by("name")
            )

class AssetForm(forms.ModelForm):
    """Form for creating and updating assets."""

    class Meta:
        model = Asset
        fields = [
            "asset_tag",
            "category",
            "manufacturer",
            "model",
            "serial_number",
            "purchase_date",
            "purchase_price",
            "warranty_end_date",
            "status",
            "description",
        ]
        widgets = {
            "purchase_date": forms.DateInput(attrs={"type": "date"}),
            "warranty_end_date": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        """Initialize the form and configure available asset categories."""

        super().__init__(*args, **kwargs)

        self.fields["category"].queryset = (
            AssetCategory.objects
            .filter(children__isnull=True)
            .distinct()
            .order_by("name")
        )

    def clean_purchase_price(self):
        """Validate the purchase price."""
        price = self.cleaned_data.get("purchase_price")

        if price is not None and price < 0:
            raise forms.ValidationError(
                "Purchase price cannot be negative."
            )

        return price

    def clean_serial_number(self):
        """Normalize the serial number."""
        serial_number = self.cleaned_data.get("serial_number")

        if serial_number:
            serial_number = serial_number.strip()

        return serial_number or None
