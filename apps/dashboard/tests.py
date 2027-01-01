from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.assets.models import Asset, AssetCategory
from apps.employees.models import Employee
from apps.licenses.models import License

User = get_user_model()


class DashboardTests(TestCase):
    """Cover dashboard permissions, drill-down links and calendar boundaries."""

    def setUp(self):
        """Create users for the three dashboard variants."""
        self.url = reverse("accounts:dashboard")
        self.today = timezone.localdate()
        self.admin = User.objects.create_user(username="admin-dash", role=User.Role.ADMIN)
        self.manager = User.objects.create_user(username="manager-dash", role=User.Role.IT_MANAGER)
        self.user = User.objects.create_user(username="worker-dash", role=User.Role.EMPLOYEE)

    def employee(self, user=None, active=True):
        """Create a profile with an optional account."""
        return Employee.objects.create(
            user=user, first_name="Jan", last_name="Nowak", employment_date=self.today,
            is_active=active, department="IT & Support", position="Developer",
        )

    def license(self, name, days=None, limit=3):
        """Create a license with a relative expiration date."""
        return License.objects.create(
            name=name, purchase_date=self.today - timedelta(days=100), seat_limit=limit,
            license_type="PER_USER", validity_period="PERPETUAL" if days is None else "ANNUAL_SUBSCRIPTION",
            expiration_date=None if days is None else self.today + timedelta(days=days),
        )

    def test_authentication_and_empty_inventory(self):
        """Require login and render useful messages even with no inventory."""
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(self.admin)
        page = self.client.get(self.url)
        self.assertContains(page, "No equipment registered")
        self.assertContains(page, "No outstanding issues")
        self.assertEqual(page.context["asset_total"], 0)

    def test_employee_profile_scope(self):
        """Exclude all other employees, organizational stats and administrative links."""
        self.client.force_login(self.user)
        self.assertContains(self.client.get(self.url), "Employee profile not linked")
        person = self.employee(self.user)
        self.assertContains(self.client.get(self.url), "no directly assigned licenses")
        self.license("My editor", 7).assignments.create(employee=person)
        self.license("My trial", -1).assignments.create(employee=person)
        self.license("Other employee software").assignments.create(employee=self.employee())
        page = self.client.get(self.url)
        self.assertContains(page, "My editor")
        self.assertNotContains(page, "Other employee software")
        self.assertNotContains(page, "Requires attention")
        self.assertNotContains(page, reverse("assets:asset_create"))
        self.assertEqual(page.context["personal_expiring"], 1)
        self.assertEqual(page.context["personal_expired"], 1)

    def test_employee_equipment_scope(self):
        """Do not show company inventory as personal equipment."""
        self.employee(self.user)
        self.client.force_login(self.user)
        category = AssetCategory.objects.create(name="Laptops")
        asset = Asset.objects.create(
            category=category, manufacturer="Example", model="Notebook", asset_tag="LT-001",
        )
        page = self.client.get(self.url)
        self.assertContains(page, "My equipment")
        self.assertNotContains(page, asset.asset_tag)
        self.assertNotContains(page, "Recently added equipment")
        self.assertNotContains(page, "Company equipment")

    def test_admin_and_manager_actions(self):
        """Show account management and renewal links only to administrators."""
        license = self.license("Soon", 3)
        for user in (self.manager, self.admin):
            self.client.force_login(user)
            page = self.client.get(self.url, {"scope": "company"})
            self.assertContains(page, reverse("assets:asset_create"))
            self.assertContains(page, reverse("licenses:license_detail", args=[license.pk]))
            for url in (
                reverse("accounts:user_create"), reverse("licenses:license_create"),
                reverse("licenses:license_renew", args=[license.pk]),
            ):
                if user.is_admin:
                    self.assertContains(page, url)
                else:
                    self.assertNotContains(page, url)

    def test_dates_and_usage(self):
        """Exclude expired and future licenses from utilization and upcoming deadlines."""
        self.client.force_login(self.manager)
        for days in (-1, 0, 7, 8, 30, 31):
            self.license(f"License {days}", days)
        future = self.license("Upcoming", 10)
        future.purchase_date = self.today + timedelta(days=1)
        future.save()
        self.license("Unlimited date", limit=2).assignments.create(employee=self.employee())
        page = self.client.get(self.url, {"scope": "company"})
        self.assertEqual(page.context["deadlines"], {"expired": 1, "critical": 2, "soon": 2})
        self.assertEqual([row["days"] for row in page.context["license_dates"]], [0, 7, 8, 30])
        self.assertEqual([row["percent"] for row in page.context["utilization"]], [50])

    def test_manager_dashboard_scope(self):
        """Only show the signed-in manager's staff on the default dashboard."""
        person = self.employee(self.user, active=False)
        person.it_manager = self.manager
        person.save()
        self.license("Past", -1).assignments.create(employee=person)
        self.license("Due", 30).assignments.create(employee=person)
        self.license("Other license", 5).assignments.create(employee=self.employee())
        self.client.force_login(self.manager)
        page = self.client.get(self.url)
        self.assertContains(page, "My resources")
        self.assertNotContains(page, "Other license")
        self.assertEqual(page.context["assignment_totals"], {"total": 2, "expired": 1, "expiring": 1, "inactive": 2})
        page = self.client.get(self.url, {"review": "expired"})
        self.assertEqual([row.license.name for row in page.context["assignment_page"]], ["Past"])
        self.client.force_login(self.admin)
        page = self.client.get(self.url)
        self.assertEqual(page.context["unassigned"], {"staff_count": 1, "license_count": 1})
        manager = page.context["it_managers"].get(pk=self.manager.pk)
        self.assertEqual((manager.staff_count, manager.license_count), (1, 2))
        self.client.force_login(self.user)
        page = self.client.get(self.url, {"scope": "company"})
        self.assertContains(page, "My IT Manager")
        self.assertContains(page, self.manager.username)
        self.assertNotContains(page, "Other license")

    def test_category_and_alert_links(self):
        """Check rollups across nested categories and compare each alert with its list."""
        self.client.force_login(self.admin)
        root = AssetCategory.objects.create(name="Computers")
        child = AssetCategory.objects.create(name="Servers", parent=root, code="SERVERS")
        leaf = AssetCategory.objects.create(name="Rack", parent=child)
        for index, days in enumerate([0, 30, 31, -1]):
            Asset.objects.create(
                category=leaf, manufacturer="Example", model="Rack", asset_tag=f"A-{index}",
                status=Asset.Status.LOST if index == 2 else Asset.Status.ACTIVE,
                warranty_end_date=self.today + timedelta(days=days),
            )
        self.license("Old", -1, 1).assignments.create(employee=self.employee(active=False))
        self.license("Free", 12)
        self.employee()
        page = self.client.get(self.url)
        self.assertEqual(page.context["asset_total"], 4)
        self.assertEqual([row["days"] for row in page.context["warranty_dates"]], [0, 30])
        self.assertEqual(page.context["categories"][0]["count"], 4)
        for group in page.context["categories"] + page.context["departments"]:
            result = self.client.get(group["url"])
            self.assertEqual(result.context["page_obj"].paginator.count, group["count"])
        for label, count, _, url in page.context["alerts"]:
            with self.subTest(alert=label):
                result = self.client.get(url)
                self.assertEqual(result.context["page_obj"].paginator.count, count)
