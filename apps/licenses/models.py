from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


class License(models.Model):
    """Track a software license, its validity period and seat limit."""

    CRITICAL_DAYS = 7
    WARNING_DAYS = 30

    class Status(models.TextChoices):
        """Classify licenses by their remaining validity."""

        ACTIVE = "active", "Active"
        SOON = "soon", "Expiring soon"
        CRITICAL = "critical", "Expiring critically"
        EXPIRED = "expired", "Expired"
        UPCOMING = "upcoming", "Upcoming"
        PERPETUAL = "perpetual", "Perpetual"

    @classmethod
    def status_filters(cls, today):
        """Use inclusive expiration dates and non-overlapping dashboard and list filters."""
        started = models.Q(purchase_date__lte=today)
        week = today + timedelta(days=cls.CRITICAL_DAYS)
        month = today + timedelta(days=cls.WARNING_DAYS)
        return {
            cls.Status.UPCOMING: models.Q(purchase_date__gt=today),
            cls.Status.PERPETUAL: started & models.Q(expiration_date__isnull=True),
            cls.Status.EXPIRED: started & models.Q(expiration_date__lt=today),
            cls.Status.CRITICAL: started & models.Q(expiration_date__range=(today, week)),
            cls.Status.SOON: started & models.Q(expiration_date__gt=week, expiration_date__lte=month),
            cls.Status.ACTIVE: started & models.Q(expiration_date__gt=month),
        }

    @property
    def status(self):
        """Return the current status without requiring scheduled database updates."""
        today = timezone.localdate()
        if self.purchase_date > today:
            return self.Status.UPCOMING
        if not self.expiration_date:
            return self.Status.PERPETUAL
        days = (self.expiration_date - today).days
        if days < 0:
            return self.Status.EXPIRED
        if days <= self.CRITICAL_DAYS:
            return self.Status.CRITICAL
        if days <= self.WARNING_DAYS:
            return self.Status.SOON
        return self.Status.ACTIVE

    @property
    def can_renew(self):
        """Allow renewal of started licenses with a defined expiration date."""
        return self.expiration_date is not None and self.purchase_date <= timezone.localdate()

    @property
    def terms(self):
        """Return the three values tracked by license history."""
        return self.expiration_date, self.validity_period, self.seat_limit

    def latest_renewal(self):
        """Return the newest renewal that has not been cancelled."""
        action = LicenseRenewal.ActionType
        return self.renewals.filter(action_type=action.RENEWAL).exclude(
            changes__action_type=action.CANCELLATION
        ).first()

    def history_matches(self):
        """Check the current terms against the most recent recorded change."""
        last = self.renewals.first()
        return last is None or self.terms == last.new_terms

    class LicenseType(models.TextChoices):
        """Describe how the license is allocated or purchased."""

        PER_USER = "PER_USER", "Per User"
        PER_DEVICE = "PER_DEVICE", "Per Device"
        PER_SERVER = "PER_SERVER", "Per Server"
        PER_CORE = "PER_CORE", "Per Core"
        CONCURRENT = "CONCURRENT", "Concurrent"
        FLOATING = "FLOATING", "Floating"
        SITE_LICENSE = "SITE_LICENSE", "Site License"
        ENTERPRISE = "ENTERPRISE", "Enterprise"
        OEM = "OEM", "OEM"
        VOLUME_LICENSE = "VOLUME_LICENSE", "Volume License"

    # Each entry defines the allowed form fields and the allocation rule shown to IT.
    ASSIGNMENT_RULES = {
        LicenseType.PER_USER: (("employees",), "One seat per employee."),
        LicenseType.PER_DEVICE: (("assets",), "One seat per device."),
        LicenseType.PER_SERVER: (("assets",), "One seat per device in the SERVERS category or any subcategory."),
        LicenseType.PER_CORE: (("assets",), "One unit per CPU core. Set the core count on the device first."),
        LicenseType.CONCURRENT: (("employees",), "One seat per active user checkout. Release it when the session ends."),
        LicenseType.FLOATING: (("employees", "assets"), "Check out one pooled seat per employee or device. Release it after use."),
        LicenseType.SITE_LICENSE: (("office",), "One unit per office, regardless of headcount."),
        LicenseType.ENTERPRISE: (("office",), "One unit per organization, regardless of headcount."),
        LicenseType.OEM: (("assets",), "One seat per device."),
        LicenseType.VOLUME_LICENSE: (("employees", "assets"), "One seat per employee or device from the same pool."),
    }

    @property
    def target_fields(self):
        """Return the permitted assignment fields for this license type."""
        return self.ASSIGNMENT_RULES.get(self.license_type, ((), ""))[0]

    @property
    def assignment_rule(self):
        """Explain how each assignment consumes the available limit."""
        return self.ASSIGNMENT_RULES.get(self.license_type, ((), "Select a license type before assigning."))[1]

    @property
    def unit_label(self):
        """Name the units represented by the license limit."""
        return {
            self.LicenseType.PER_CORE: "cores",
            self.LicenseType.SITE_LICENSE: "offices",
            self.LicenseType.ENTERPRISE: "organizations",
        }.get(self.license_type, "seats")

    def asset_units(self, asset):
        """Return zero for incompatible equipment or the required number of units."""
        if "assets" not in self.target_fields:
            return 0
        if self.license_type == self.LicenseType.PER_SERVER and not asset.is_server:
            return 0
        if self.license_type == self.LicenseType.PER_CORE:
            return asset.core_count or 0
        return 1

    class ValidityPeriod(models.TextChoices):
        """Describe the duration or renewal period of a license."""

        PERPETUAL = "PERPETUAL", "Perpetual"
        MONTHLY_SUBSCRIPTION = "MONTHLY_SUBSCRIPTION", "Monthly Subscription"
        ANNUAL_SUBSCRIPTION = "ANNUAL_SUBSCRIPTION", "Annual Subscription"
        MULTI_YEAR_SUBSCRIPTION = "MULTI_YEAR_SUBSCRIPTION", "Multi-year Subscription"
        TRIAL = "TRIAL", "Trial"

    name = models.CharField(max_length=150, verbose_name="Software name")
    vendor = models.CharField(max_length=100, blank=True)
    license_type = models.CharField(max_length=32, choices=LicenseType.choices)
    validity_period = models.CharField(max_length=32, choices=ValidityPeriod.choices)
    seat_limit = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    legacy_seats = models.PositiveIntegerField(default=0)
    purchase_date = models.DateField()
    expiration_date = models.DateField(
        blank=True,
        null=True,
        help_text="Leave blank for a perpetual license.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        """Display the software name in model labels."""
        return self.name

    @classmethod
    def with_usage(cls):
        """Count assigned and previously recorded seats in a single query."""
        return cls.objects.annotate(
            usage_count=models.F("legacy_seats") + models.Sum("assignments__units", default=0)
        )

    @property
    def used_seats(self):
        """Return the number of seats in use, including legacy records."""
        if hasattr(self, "usage_count"):
            return self.usage_count
        if not self.pk:
            return self.legacy_seats
        return self.legacy_seats + self.assignments.aggregate(total=models.Sum("units", default=0))["total"]

    @property
    def available_seats(self):
        """Return the number of unallocated seats."""
        return self.seat_limit - self.used_seats

    @property
    def is_expired(self):
        """Keep the license valid through its expiration date."""
        return self.expiration_date is not None and self.expiration_date < timezone.localdate()

    def clean(self):
        """Check the validity period and prevent reducing the limit below usage."""
        super().clean()
        errors = {}
        if self.seat_limit is not None and self.used_seats > self.seat_limit:
            errors["seat_limit"] = "The seat limit cannot be lower than current usage."
        if self.purchase_date and self.expiration_date and self.expiration_date < self.purchase_date:
            errors["expiration_date"] = "Expiration date cannot precede purchase date."
        elif self.validity_period == self.ValidityPeriod.PERPETUAL:
            if self.expiration_date:
                errors["expiration_date"] = "A perpetual license cannot have an expiration date."
        elif self.validity_period and not self.expiration_date:
            errors["expiration_date"] = "Enter an expiration date for a subscription or trial."
        if errors:
            raise ValidationError(errors)

    class Meta:
        ordering = ["name", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(seat_limit__gte=1, legacy_seats__lte=models.F("seat_limit")),
                name="licenses_valid_seats",
            ),
            models.CheckConstraint(
                condition=models.Q(expiration_date__isnull=True)
                | models.Q(expiration_date__gte=models.F("purchase_date")),
                name="licenses_valid_dates",
            ),
        ]


class LicenseRenewal(models.Model):
    """Keep a chronological record of renewals, corrections, reversals and limit changes."""

    class ActionType(models.TextChoices):
        RENEWAL = "RENEWAL", "Renewal"
        CORRECTION = "CORRECTION", "Correction"
        CANCELLATION = "CANCELLATION", "Cancellation"
        LIMIT_CHANGE = "LIMIT_CHANGE", "Limit change"

    action_type = models.CharField(max_length=16, choices=ActionType.choices, default=ActionType.RENEWAL)
    original_renewal = models.ForeignKey(
        "self", on_delete=models.CASCADE, related_name="changes", null=True, blank=True,
    )

    license = models.ForeignKey(License, on_delete=models.CASCADE, related_name="renewals")
    renewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    username = models.CharField(max_length=150)
    renewal_date = models.DateField()
    previous_expiration_date = models.DateField(null=True, blank=True)
    new_expiration_date = models.DateField(null=True, blank=True)
    previous_seat_limit = models.PositiveIntegerField()
    new_seat_limit = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    previous_validity_period = models.CharField(max_length=32, choices=License.ValidityPeriod.choices, blank=True)
    new_validity_period = models.CharField(max_length=32, choices=License.ValidityPeriod.choices, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-renewal_date", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["original_renewal"], condition=models.Q(action_type="CANCELLATION"),
                name="licenses_one_cancellation",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(action_type__in=["RENEWAL", "LIMIT_CHANGE"], original_renewal__isnull=True)
                    | (models.Q(action_type__in=["CORRECTION", "CANCELLATION"], original_renewal__isnull=False)
                       & ~models.Q(notes=""))
                ),
                name="licenses_change_requires_reason",
            ),
        ]

    @property
    def new_terms(self):
        """Return the state immediately after this operation."""
        return self.new_expiration_date, self.new_validity_period, self.new_seat_limit

    def has_later_limit_change(self):
        """Protect independently purchased seats, including changes made on the same day."""
        return self.license.renewals.filter(action_type=self.ActionType.LIMIT_CHANGE, pk__gt=self.pk).exists()

    def apply(self, license, user):
        """Append a validated event and update the locked license in the caller's transaction."""
        self.license = license
        self.renewed_by = user
        self.username = user.get_username()
        self.previous_expiration_date, self.previous_validity_period, self.previous_seat_limit = license.terms
        self.save(force_insert=True)
        license.expiration_date, license.validity_period, license.seat_limit = self.new_terms
        license.save(update_fields=["expiration_date", "seat_limit", "validity_period", "updated_at"])
        return self


class LicenseAssignment(models.Model):
    """Record the units reserved for a single target at assignment time."""

    license = models.ForeignKey(License, on_delete=models.CASCADE, related_name="assignments")
    employee = models.ForeignKey(
        "employees.Employee", on_delete=models.CASCADE, null=True, blank=True,
        related_name="license_assignments",
    )
    asset = models.ForeignKey(
        "assets.Asset", on_delete=models.CASCADE, null=True, blank=True,
        related_name="license_assignments",
    )
    office = models.CharField(max_length=120, blank=True)
    units = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    assigned_at = models.DateTimeField(auto_now_add=True)

    def matches_license(self, license):
        """Check that the target and recorded usage fit the proposed licensing rules."""
        if self.asset_id:
            return license.asset_units(self.asset) == self.units
        field = "employees" if self.employee_id else "office"
        return field in license.target_fields and self.units == 1

    @property
    def needs_review(self):
        """Flag older allocations that predate type restrictions."""
        return not self.matches_license(self.license)

    class Meta:
        ordering = ["-assigned_at", "-pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(units__gte=1), name="licenses_positive_units"),
            models.CheckConstraint(
                condition=(
                    models.Q(employee__isnull=False, asset__isnull=True, office="")
                    | models.Q(employee__isnull=True, asset__isnull=False, office="")
                    | (models.Q(employee__isnull=True, asset__isnull=True) & ~models.Q(office=""))
                ),
                name="licenses_one_target",
            ),
            models.UniqueConstraint(fields=["license", "employee"], name="licenses_unique_employee"),
            models.UniqueConstraint(fields=["license", "asset"], name="licenses_unique_asset"),
            models.UniqueConstraint(
                fields=["license", "office"], condition=~models.Q(office=""), name="licenses_unique_office",
            ),
        ]
