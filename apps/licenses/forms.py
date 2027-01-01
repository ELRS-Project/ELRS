from calendar import monthrange
from datetime import timedelta

from django import forms
from django.utils import timezone

from apps.assets.models import Asset, AssetCategory
from apps.employees.models import Employee
from .models import License, LicenseAssignment, LicenseRenewal


def suggested_expiration(base, period, years=2):
    """Advance calendar months and clamp the day to the last day of the new month."""
    if period == License.ValidityPeriod.PERPETUAL:
        return None
    if period == License.ValidityPeriod.TRIAL:
        return base + timedelta(days=30)
    months = {
        License.ValidityPeriod.MONTHLY_SUBSCRIPTION: 1,
        License.ValidityPeriod.ANNUAL_SUBSCRIPTION: 12,
        License.ValidityPeriod.MULTI_YEAR_SUBSCRIPTION: years * 12,
    }[period]
    year, month = divmod(base.year * 12 + base.month - 1 + months, 12)
    return base.replace(year=year, month=month + 1, day=min(base.day, monthrange(year, month + 1)[1]))


class LicenseRenewalForm(forms.ModelForm):
    """Validate a renewal against current usage and the last saved license terms."""

    version = forms.CharField(widget=forms.HiddenInput)
    years = forms.IntegerField(label="Number of years", min_value=2, max_value=100, initial=2, required=False)

    class Meta:
        model = LicenseRenewal
        fields = [
            "renewal_date", "new_validity_period", "years", "new_expiration_date",
            "new_seat_limit", "notes", "version",
        ]
        labels = {"new_validity_period": "Renewal period", "new_seat_limit": "New usage limit"}
        widgets = {
            "renewal_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "new_expiration_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, license, *args, **kwargs):
        """Preselect current terms and suggest an extension from the later date."""
        super().__init__(*args, **kwargs)
        self.license = license
        today = timezone.localdate()
        self.fields["new_validity_period"].required = True
        period = license.validity_period or License.ValidityPeriod.ANNUAL_SUBSCRIPTION
        self.initial.update({
            "version": license.updated_at.isoformat(),
            "renewal_date": today,
            "new_validity_period": period,
            "new_seat_limit": license.seat_limit,
        })
        try:
            self.initial["new_expiration_date"] = suggested_expiration(max(license.expiration_date, today), period)
        except (ValueError, OverflowError):
            self.initial["new_expiration_date"] = None
        if period != License.ValidityPeriod.TRIAL:
            self.fields["new_validity_period"].choices = [
                choice for choice in License.ValidityPeriod.choices if choice[0] != License.ValidityPeriod.TRIAL
            ]
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
        self.fields["renewal_date"].widget.attrs.update(min=license.purchase_date.isoformat(), max=today.isoformat())
        self.fields["new_seat_limit"].widget.attrs["min"] = max(1, license.used_seats)

    def clean(self):
        """Reject stale submissions, shortened terms and limits below current usage."""
        data = super().clean()
        license = self.license
        if not license.history_matches():
            raise forms.ValidationError("Resolve the license history discrepancy before renewing.")
        if data.get("version") != license.updated_at.isoformat():
            raise forms.ValidationError("The license has changed. Reload this page before renewing.")
        if self.errors:
            return data
        today = timezone.localdate()
        renewed = data["renewal_date"]
        if not license.purchase_date <= renewed <= today or license.renewals.filter(renewal_date__gt=renewed).exists():
            self.add_error("renewal_date", "Use a date from the purchase or last renewal through today.")
        if data["new_seat_limit"] < license.used_seats:
            self.add_error("new_seat_limit", "The limit cannot be lower than current usage.")
        period = data["new_validity_period"]
        if period == License.ValidityPeriod.PERPETUAL:
            data["new_expiration_date"] = None
            return data
        if period == License.ValidityPeriod.MULTI_YEAR_SUBSCRIPTION and not data.get("years"):
            self.add_error("years", "Enter the number of years.")
            return data
        if not data.get("new_expiration_date"):
            try:
                data["new_expiration_date"] = suggested_expiration(
                    max(renewed, license.expiration_date), period, data.get("years") or 2
                )
            except (ValueError, OverflowError):
                self.add_error("new_expiration_date", "Enter a valid expiration date.")
                return data
        expiration = data["new_expiration_date"]
        if expiration <= license.expiration_date or expiration <= renewed or expiration < today:
            self.add_error("new_expiration_date", "Extend the previous term beyond the renewal date and cover today.")
        return data

    def save(self, user):
        """Persist the before and after values inside the caller's renewal transaction."""
        return super().save(commit=False).apply(self.license, user)


class LicenseChangeForm(forms.Form):
    """Validate changes against the latest terms while the view holds the license lock."""

    version = forms.CharField(widget=forms.HiddenInput)
    new_validity_period = forms.ChoiceField(label="Corrected period", choices=License.ValidityPeriod.choices)
    new_expiration_date = forms.DateField(
        label="Corrected expiration date", required=False,
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
    )
    new_seat_limit = forms.IntegerField(label="New usage limit", min_value=1, max_value=2147483647)
    notes = forms.CharField(label="Reason", widget=forms.Textarea(attrs={"rows": 3}))

    def __init__(self, license, action, original, *args, **kwargs):
        """Only expose the fields that this operation may change."""
        super().__init__(*args, **kwargs)
        self.license = license
        self.action = action
        self.original = original
        self.keep_limit = bool(original and original.has_later_limit_change())
        self.limit = license.seat_limit
        self.expiration = license.expiration_date
        self.period = license.validity_period
        actions = LicenseRenewal.ActionType
        if action == actions.CANCELLATION:
            self.expiration = original.previous_expiration_date
            self.period = original.previous_validity_period
            if not self.keep_limit:
                self.limit = original.previous_seat_limit
        if action != actions.CORRECTION:
            del self.fields["new_validity_period"]
            del self.fields["new_expiration_date"]
        if action == actions.CANCELLATION or self.keep_limit:
            del self.fields["new_seat_limit"]
        if action == actions.LIMIT_CHANGE:
            self.fields["notes"].required = False
            self.fields["notes"].label = "Notes"
        self.initial.update({
            "version": license.updated_at.isoformat(),
            "new_validity_period": self.period,
            "new_expiration_date": self.expiration,
            "new_seat_limit": self.limit,
        })
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-select" if isinstance(field.widget, forms.Select) else "form-control"

    def clean(self):
        """Reject obsolete forms, invalid corrections and changes that would exceed capacity."""
        data = super().clean()
        license = self.license
        actions = LicenseRenewal.ActionType
        if data.get("version") != license.updated_at.isoformat():
            raise forms.ValidationError("The license has changed. Reload the details and try again.")
        if self.errors:
            return data
        consistent = license.history_matches()
        if not consistent and self.action == actions.LIMIT_CHANGE:
            raise forms.ValidationError("Resolve the license history discrepancy before changing the limit.")
        self.limit = data.get("new_seat_limit", self.limit)
        if self.limit < license.used_seats:
            raise forms.ValidationError("Release excess assignments before reducing the limit below current usage.")
        if self.action == actions.CORRECTION:
            self.period = data["new_validity_period"]
            self.expiration = data["new_expiration_date"]
            if self.period == License.ValidityPeriod.PERPETUAL:
                self.expiration = None
            elif not self.expiration or self.expiration <= max(
                self.original.previous_expiration_date, self.original.renewal_date
            ):
                self.add_error("new_expiration_date", "A correction must extend the original term. To reverse it, use Undo renewal.")
                return data
        if self.expiration and self.expiration < license.purchase_date:
            raise forms.ValidationError("The restored expiration cannot be earlier than the purchase date.")
        if consistent and self.action != actions.CANCELLATION and license.terms == (self.expiration, self.period, self.limit):
            raise forms.ValidationError("Change at least one value before confirming.")
        return data

    def save(self, user):
        """Record a new event without changing the source renewal or its corrections."""
        event = LicenseRenewal(
            action_type=self.action, original_renewal=self.original,
            renewal_date=timezone.localdate(), notes=self.cleaned_data["notes"],
            new_expiration_date=self.expiration, new_validity_period=self.period, new_seat_limit=self.limit,
        )
        return event.apply(self.license, user)


class LicenseForm(forms.ModelForm):
    """Create or edit a software license and its seat limit."""

    def __init__(self, *args, **kwargs):
        """Show the legacy seat count only while old allocations remain."""
        super().__init__(*args, **kwargs)
        self.first_event = self.instance.renewals.last() if self.instance.pk else None
        if self.first_event:
            for name in ("expiration_date", "validity_period", "seat_limit"):
                self.fields[name].disabled = True
            self.fields["validity_period"].required = False
            self.fields["purchase_date"].widget.attrs["max"] = self.first_event.renewal_date.isoformat()
        if self.instance.legacy_seats:
            field = self.fields["legacy_seats"]
            field.label = "Previously recorded seats without a target"
            field.help_text = "Reduce this count to release old seats before assigning them by name."
            field.max_value = self.instance.legacy_seats
            field.widget.attrs["max"] = self.instance.legacy_seats
        else:
            del self.fields["legacy_seats"]

    def clean_purchase_date(self):
        """Keep the original purchase before or on the first recorded operation."""
        value = self.cleaned_data["purchase_date"]
        if self.first_event and value > self.first_event.renewal_date:
            raise forms.ValidationError("Purchase date cannot be later than the first history entry.")
        return value

    def clean_legacy_seats(self):
        """Allow existing manual allocations to be reduced only."""
        seats = self.cleaned_data["legacy_seats"]
        if seats > self.instance.legacy_seats:
            raise forms.ValidationError("Use assignments to allocate new seats.")
        return seats

    def clean_license_type(self):
        """Prevent reinterpreting existing assignments under incompatible rules."""
        value = self.cleaned_data["license_type"]
        if self.instance.pk and value != self.instance.license_type:
            proposed = License(license_type=value)
            for row in self.instance.assignments.select_related("asset"):
                if not row.matches_license(proposed) or (
                    row.office and License.LicenseType.ENTERPRISE in (value, self.instance.license_type)
                ):
                    raise forms.ValidationError("Release incompatible assignments before changing the license type.")
        return value

    class Meta:
        model = License
        labels = {"seat_limit": "Usage limit"}
        help_texts = {
            "seat_limit": "Enter the number of cores for Per Core, offices for Site License, organizations for Enterprise or seats for other types.",
        }
        fields = [
            "name",
            "vendor",
            "license_type",
            "validity_period",
            "seat_limit",
            "legacy_seats",
            "purchase_date",
            "expiration_date",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "vendor": forms.TextInput(attrs={"class": "form-control"}),
            "license_type": forms.Select(attrs={"class": "form-select"}),
            "validity_period": forms.Select(attrs={"class": "form-select"}),
            "seat_limit": forms.NumberInput(attrs={"class": "form-control", "min": 1}),
            "legacy_seats": forms.NumberInput(attrs={"class": "form-control", "min": 0}),
            "purchase_date": forms.DateInput(
                format="%Y-%m-%d", attrs={"class": "form-control", "type": "date"}
            ),
            "expiration_date": forms.DateInput(
                format="%Y-%m-%d", attrs={"class": "form-control", "type": "date"}
            ),
        }


class EmployeeChoiceField(forms.ModelMultipleChoiceField):
    """Distinguish employees who share the same name."""

    def label_from_instance(self, employee):
        """Add the department and employee ID to the selection label."""
        return f"{employee} — {employee.department} (#{employee.pk})"


class CoreAssetChoiceField(forms.ModelMultipleChoiceField):
    """Show the number of license units required by each device."""

    def label_from_instance(self, asset):
        """Include the CPU core count beside the asset tag."""
        return f"{asset} ({asset.core_count} cores)"


class LicenseAssignmentForm(forms.Form):
    """Validate a batch of assignments for a single license."""

    employees = EmployeeChoiceField(
        queryset=Employee.objects.none(), required=False,
        widget=forms.SelectMultiple(attrs={"class": "form-select searchable-select"}),
    )
    assets = forms.ModelMultipleChoiceField(
        queryset=Asset.objects.none(), required=False, label="Equipment",
        widget=forms.SelectMultiple(attrs={"class": "form-select searchable-select"}),
    )
    office = forms.CharField(
        max_length=120, required=False,
        widget=forms.TextInput(attrs={"class": "form-control", "list": "offices"}),
    )

    def __init__(self, license, *args, employee_choices=None, **kwargs):
        """Offer active employees and equipment without this license."""
        super().__init__(*args, **kwargs)
        self.license = license
        for field in set(self.fields) - set(license.target_fields):
            del self.fields[field]
        if "employees" in self.fields:
            employees = employee_choices if employee_choices is not None else Employee.objects.all()
            self.fields["employees"].queryset = employees.filter(is_active=True).exclude(
                license_assignments__license=license
            )
        if "assets" in self.fields:
            assets = Asset.objects.filter(status=Asset.Status.ACTIVE).exclude(
                license_assignments__license=license
            )
            if license.license_type == License.LicenseType.PER_SERVER:
                assets = assets.filter(category_id__in=AssetCategory.server_category_ids())
                self.fields["assets"].label = "Servers"
            elif license.license_type == License.LicenseType.PER_CORE:
                assets = assets.filter(core_count__gt=0, core_count__lte=license.available_seats)
                self.fields["assets"] = CoreAssetChoiceField(
                    queryset=assets, required=False, label="Equipment (CPU cores)",
                    widget=self.fields["assets"].widget,
                )
            self.fields["assets"].queryset = assets
        if license.license_type == License.LicenseType.ENTERPRISE:
            self.fields["office"].label = "Organization"

    def clean_office(self):
        """Normalize whitespace and reject duplicate office names regardless of case."""
        office = " ".join(self.cleaned_data["office"].split())
        if office:
            for existing in self.license.assignments.exclude(office="").values_list("office", flat=True):
                if existing.casefold() == office.casefold():
                    raise forms.ValidationError("This location or organization already has this license.")
        return office

    def clean(self):
        """Require at least one target and enough seats for the entire selection."""
        data = super().clean()
        if self.errors:
            return data
        if any(self.data.get(key) for key in self.base_fields if key not in self.fields):
            raise forms.ValidationError("This license type does not allow the selected target.")
        self.rows = [LicenseAssignment(license=self.license, employee=e) for e in data.get("employees", ())]
        for asset in data.get("assets", ()):
            units = self.license.asset_units(asset)
            if not units:
                raise forms.ValidationError("This device is incompatible with the license.")
            self.rows.append(LicenseAssignment(license=self.license, asset=asset, units=units))
        if data.get("office"):
            self.rows.append(LicenseAssignment(license=self.license, office=data["office"]))
        if not self.rows:
            raise forms.ValidationError("Select at least one eligible target.")
        if sum(row.units for row in self.rows) > self.license.available_seats:
            raise forms.ValidationError("Not enough available seats for this selection.")
        return data

    def save(self):
        """Create one assignment per validated target in a single batch."""
        if not self.is_valid():
            raise ValueError("Cannot save invalid assignments.")
        LicenseAssignment.objects.bulk_create(self.rows)
