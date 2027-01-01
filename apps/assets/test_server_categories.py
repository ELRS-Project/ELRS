from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.accounts.models import User
from apps.licenses.forms import LicenseAssignmentForm
from apps.licenses.models import License
from apps.licenses.panels import license_panel
from .forms import AssetCategoryForm, AssetForm
from .models import Asset, AssetCategory


class ServerCategoryTests(TestCase):
    """Verify server eligibility across the category tree and both assignment paths."""

    def setUp(self):
        """Build a nested server branch and a separate equipment category."""
        self.root = AssetCategory.objects.create(name="Servers", code="servers")
        self.rack = AssetCategory.objects.create(name="Rack", parent=self.root)
        self.leaf = AssetCategory.objects.create(name="2U", parent=self.rack)
        self.other = AssetCategory.objects.create(name="Laptops")
        self.server = Asset.objects.create(asset_tag="SRV", category=self.leaf, manufacturer="A", model="B")
        self.laptop = Asset.objects.create(asset_tag="LT", category=self.other, manufacturer="A", model="C")
        self.license = License.objects.create(
            name="Server backup", license_type="PER_SERVER", validity_period="PERPETUAL",
            seat_limit=3, purchase_date=timezone.localdate(),
        )

    def test_code_and_form_fields(self):
        """Allow multiple missing codes and reject duplicate codes regardless of case."""
        self.assertNotIn("is_server", AssetForm().fields)
        self.assertFalse(AssetForm().fields["core_count"].required)
        self.assertEqual(self.root.code, "SERVERS")
        self.assertIsNone(self.leaf.code)
        duplicate = AssetCategoryForm({"name": "Other", "code": "servers"})
        self.assertIn("code", duplicate.errors)
        self.assertTrue(AssetCategoryForm({"name": "Peripheral", "code": ""}).is_valid())

    def test_direct_and_nested_servers_survive_rename(self):
        """Use codes and ancestry even when another branch takes the old name."""
        self.root.name = "Serwery"
        self.root.save()
        self.other.name = "Servers"
        self.other.save()
        self.assertTrue(Asset(category=self.root).is_server)
        self.assertTrue(self.server.is_server)
        self.assertFalse(self.laptop.is_server)
        manager = User(role=User.Role.IT_MANAGER)
        self.assertIn(self.license, license_panel(manager, self.server)["choices"])
        self.assertNotIn(self.license, license_panel(manager, self.laptop)["choices"])
        invalid = LicenseAssignmentForm(self.license, {"assets": [self.laptop.pk]})
        self.assertFalse(invalid.is_valid())
        form = LicenseAssignmentForm(self.license, {"assets": [self.server.pk]})
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertEqual(self.license.used_seats, 1)

    def test_protect_assigned_server_and_parent_categories(self):
        """Block moves or code changes that would invalidate an existing assignment."""
        assignment = self.license.assignments.create(asset=self.server)
        self.server.category = self.other
        with self.assertRaisesMessage(ValidationError, "Release Per Server"):
            self.server.clean()
        move = {"name": self.rack.name, "parent": self.other.pk, "code": ""}
        self.assertFalse(AssetCategoryForm(move, instance=self.rack).is_valid())
        self.assertFalse(AssetCategoryForm({"name": "Servers", "code": "OTHER"}, instance=self.root).is_valid())
        assignment.delete()
        form = AssetCategoryForm(move, instance=self.rack)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.server.refresh_from_db()
        self.assertFalse(self.server.is_server)

    @override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
    def test_seed_server_subcategories(self):
        """Check that the demo devices and their licenses use the seeded hierarchy."""
        call_command("seed_test_data", reset=True, noinput=True, stdout=StringIO())
        servers = Asset.objects.filter(category_id__in=AssetCategory.server_category_ids())
        self.assertSetEqual(set(servers.values_list("category__code", flat=True)), {
            "RACK_SERVERS", "TOWER_SERVERS", "BLADE_SERVERS",
        })
        self.assertEqual(servers.count(), 3)
        self.assertEqual(License.objects.get(name="SQL Server Standard").used_seats, 20)
        self.assertEqual(servers.filter(license_assignments__license__license_type="PER_SERVER").count(), 3)
