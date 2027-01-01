from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import License, LicenseRenewal


User = get_user_model()


class LicenseHistoryTests(TestCase):
    """Exercise all history operations through their authenticated views."""

    def setUp(self):
        """Start with two sites covered by a license that expires next week."""
        self.admin = User.objects.create_user(username="history_admin", role=User.Role.ADMIN)
        self.client.force_login(self.admin)
        self.today = timezone.localdate()
        self.expiry = self.today + timedelta(days=7)
        self.license = License.objects.create(
            name="Branch access", seat_limit=2, license_type="SITE_LICENSE",
            validity_period="ANNUAL_SUBSCRIPTION", purchase_date=self.today - timedelta(days=365),
            expiration_date=self.expiry,
        )
        self.license.assignments.create(office="HQ")
        self.license.assignments.create(office="West")
        self.detail = self.url("license_detail")

    def url(self, name, *args):
        """Build a URL scoped to this license."""
        return reverse(f"licenses:{name}", args=[self.license.pk, *args])

    def post(self, url, **values):
        """Submit a versioned form and reload the saved state."""
        data = {"version": self.license.updated_at.isoformat(), **values}
        response = self.client.post(url, data)
        self.license.refresh_from_db()
        return response

    def renew(self, days=180):
        """Create a real renewal using the existing form."""
        response = self.post(
            self.url("license_renew"), renewal_date=self.today, new_validity_period="ANNUAL_SUBSCRIPTION",
            new_expiration_date=self.today + timedelta(days=days), new_seat_limit=4,
        )
        self.assertRedirects(response, self.detail)
        return self.license.latest_renewal()

    def test_edit_locks_history_fields_and_purchase_date(self):
        """Ignore forged edits to protected fields and reject late purchase dates."""
        self.renew()
        terms = self.license.terms
        edit = self.url("license_edit")
        data = {
            "name": "New name", "license_type": "SITE_LICENSE", "purchase_date": self.today,
            "seat_limit": 99, "validity_period": "PERPETUAL", "expiration_date": "",
        }
        self.assertRedirects(self.client.post(edit, data), self.detail)
        self.license.refresh_from_db()
        self.assertEqual(self.license.name, "New name")
        self.assertEqual(self.license.terms, terms)
        data["purchase_date"] = self.today + timedelta(days=1)
        self.assertIn("purchase_date", self.client.post(edit, data).context["form"].errors)
        self.assertEqual(self.license.renewals.count(), 1)

    def test_correct_then_undo(self):
        """Keep the original event intact and restore its previous terms."""
        original = self.renew()
        correction = self.url("license_correct_renewal", original.pk)
        undo = self.url("license_undo_renewal", original.pk)
        for url in (correction, undo):
            self.assertContains(self.client.get(self.detail), url)
            self.assertEqual(self.client.get(url).status_code, 200)
            self.assertIn("notes", self.post(url, notes="  ").context["form"].errors)
        self.assertEqual(self.license.renewals.count(), 1)
        new_end = self.today + timedelta(days=60)
        response = self.post(correction, new_expiration_date=new_end, new_validity_period="MONTHLY_SUBSCRIPTION",
                             new_seat_limit=3, notes="Correct term")
        self.assertRedirects(response, self.detail)
        self.assertEqual(self.license.terms, (new_end, "MONTHLY_SUBSCRIPTION", 3))
        original.refresh_from_db()
        self.assertEqual(original.new_expiration_date, self.today + timedelta(days=180))
        self.assertRedirects(self.post(undo, notes="Wrong contract"), self.detail)
        self.assertEqual(self.license.terms, (self.expiry, "ANNUAL_SUBSCRIPTION", 2))
        self.assertEqual(self.license.used_seats, 2)
        self.assertIsNone(self.license.latest_renewal())
        self.assertEqual(self.post(undo, notes="Again").status_code, 404)
        self.assertEqual(list(original.changes.values_list("action_type", flat=True)), ["CANCELLATION", "CORRECTION"])
        self.assertEqual(self.license.renewals.first().renewed_by, self.admin)

    def test_preserve_later_limit(self):
        """Ignore forged limits on corrections and cancellations following a separate change."""
        original = self.renew()
        url = self.url("license_change_limit")
        self.assertRedirects(self.post(url, new_seat_limit=8), self.detail)
        self.assertEqual(self.license.expiration_date, original.new_expiration_date)
        self.assertRedirects(self.post(
            self.url("license_correct_renewal", original.pk), new_validity_period="ANNUAL_SUBSCRIPTION",
            new_expiration_date=self.today + timedelta(days=90), new_seat_limit=99, notes="Fix date",
        ), self.detail)
        self.assertEqual(self.license.seat_limit, 8)
        self.assertRedirects(self.post(self.url("license_undo_renewal", original.pk), notes="Duplicate"), self.detail)
        self.assertEqual(self.license.terms, (self.expiry, "ANNUAL_SUBSCRIPTION", 8))
        self.assertTrue(self.license.history_matches())

    def test_insufficient_capacity_and_stale_submission(self):
        """Prevent losing allocated units and reject a stale form."""
        version = self.license.updated_at.isoformat()
        original = self.renew()
        self.license.assignments.create(office="East")
        undo = self.url("license_undo_renewal", original.pk)
        self.assertContains(self.post(undo, notes="Wrong term"), "Release excess")
        limit = self.url("license_change_limit")
        self.assertContains(self.post(limit, new_seat_limit=2), "Release excess")
        self.assertContains(self.post(limit, new_seat_limit=8, version=version), "license has changed")
        self.assertEqual(self.license.renewals.count(), 1)
        self.assertEqual(self.license.seat_limit, 4)

    def test_latest_only_and_permissions(self):
        """Disallow older renewals, cross-license URLs and non-administrators."""
        first = self.renew()
        last = self.renew(days=400)
        for name in ("license_correct_renewal", "license_undo_renewal"):
            self.assertEqual(self.client.get(self.url(name, first.pk)).status_code, 404)
            self.assertEqual(self.client.get(self.url(name, last.pk + 100)).status_code, 404)
        urls = [self.url("license_change_limit"), self.url("license_correct_renewal", last.pk),
                self.url("license_undo_renewal", last.pk)]
        for role in (User.Role.IT_MANAGER, User.Role.EMPLOYEE):
            self.client.force_login(User.objects.create_user(username=role.value, role=role))
            for url in urls:
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(self.admin)
        self.assertRedirects(self.post(urls[-1], notes="Duplicate"), self.detail)
        self.assertEqual(self.license.latest_renewal(), first)

    def test_limit_change_on_perpetual_license(self):
        """Allow the first history entry to be a limit change with no expiration."""
        self.license.validity_period = "PERPETUAL"
        self.license.expiration_date = None
        self.license.save()
        self.assertRedirects(self.post(self.url("license_change_limit"), new_seat_limit=6), self.detail)
        self.assertEqual(self.license.terms, (None, "PERPETUAL", 6))
        self.assertIsNone(self.license.latest_renewal())
        self.assertTrue(self.client.get(self.url("license_edit")).context["form"].fields["seat_limit"].disabled)

    def test_detect_historical_drift(self):
        """Show a warning when a past direct edit reverted the license expiration."""
        original = self.renew()
        License.objects.filter(pk=self.license.pk).update(expiration_date=self.expiry)
        self.assertContains(self.client.get(self.detail), "Current terms differ")
        self.assertContains(self.post(self.url("license_change_limit"), new_seat_limit=8), "discrepancy")
        self.assertRedirects(self.post(self.url("license_undo_renewal", original.pk), notes="Confirm reversal"), self.detail)
        self.assertTrue(self.license.history_matches())

    @override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
    def test_seed_history(self):
        """Ensure every demo event type is present and the current terms match history."""
        call_command("seed_test_data", reset=True, noinput=True, stdout=StringIO())
        self.assertEqual(set(LicenseRenewal.objects.values_list("action_type", flat=True)),
                         set(LicenseRenewal.ActionType.values))
        for license in License.objects.all():
            self.assertTrue(license.history_matches())
