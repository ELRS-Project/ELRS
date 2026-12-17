from django.db import models
from django.db.models import Q
from django.core.exceptions import ValidationError

class AssetCategory(models.Model):
    """Represent a category of IT equipment."""

    name = models.CharField(
        max_length=100,
        verbose_name="Name",
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
        verbose_name="Parent category",
    )
    description = models.TextField(
        blank=True,
        verbose_name="Description",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Created at",
    )

    class Meta:
        verbose_name = "Asset category"
        verbose_name_plural = "Asset categories"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["name"],
                condition=Q(parent__isnull=True),
                name="unique_root_asset_category_name",
            ),
            models.UniqueConstraint(
                fields=["name", "parent"],
                condition=Q(parent__isnull=False),
                name="unique_child_asset_category_name",
            ),
        ]

    def clean(self):
        """Validate the category hierarchy."""

        super().clean()

        ancestor = self.parent

        while ancestor is not None:
            if self.pk and ancestor.pk == self.pk:
                raise ValidationError({
                    "parent": "A category cannot be its own ancestor."
                })

            ancestor = ancestor.parent

    def __str__(self):
        return self.name

class Asset(models.Model):
    """Represent an individual IT asset."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        MAINTENANCE = "MAINTENANCE", "Maintenance"
        RETIRED = "RETIRED", "Retired"
        LOST = "LOST", "Lost"

    asset_tag = models.CharField(
        max_length=50,
        unique=True,
        verbose_name="Asset tag",
    )
    category = models.ForeignKey(
        AssetCategory,
        on_delete=models.PROTECT,
        related_name="assets",
        verbose_name="Category",
    )
    manufacturer = models.CharField(
        max_length=100,
        verbose_name="Manufacturer",
    )
    model = models.CharField(
        max_length=100,
        verbose_name="Model",
    )
    serial_number = models.CharField(
        max_length=100,
        unique=True,
        null=True,
        blank=True,
        verbose_name="Serial number",
    )
    purchase_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Purchase date",
    )
    purchase_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        verbose_name="Purchase price",
    )
    warranty_end_date = models.DateField(
        null=True,
        blank=True,
        verbose_name="Warranty end date",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
        verbose_name="Status",
    )
    description = models.TextField(
        blank=True,
        verbose_name="Description",
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name="Created at",
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name="Updated at",
    )

    class Meta:
        verbose_name = "Asset"
        verbose_name_plural = "Assets"
        ordering = ["asset_tag"]
        constraints = [
            models.CheckConstraint(
                condition=Q(purchase_price__gte=0) | Q(purchase_price__isnull=True),
                name="asset_purchase_price_non_negative",
            ),
        ]

    def __str__(self):
        return f"{self.asset_tag} - {self.manufacturer} {self.model}"

    def clean(self):
        """Validate asset data."""

        super().clean()

        if self.category_id and self.category.children.exists():
            original_category_id = None

            if self.pk:
                original_category_id = (
                    Asset.objects
                    .filter(pk=self.pk)
                    .values_list("category_id", flat=True)
                    .first()
                )

            if self.category_id != original_category_id:
                raise ValidationError({
                    "category": "Assets can only be assigned to leaf categories."
                })

        if (
                self.purchase_date
                and self.warranty_end_date
                and self.warranty_end_date < self.purchase_date
        ):
            raise ValidationError({
                "warranty_end_date": "Warranty end date cannot be earlier than purchase date."
            })
