from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.licenses.models import License
from .forms import EmployeeForm
from .models import Employee

User = get_user_model()


class ITManagerTests(TestCase):
    """Check employee ownership, manager changes and both license entry points."""

    def setUp(self):
        self.admin = User.objects.create_user(username="admin", role=User.Role.ADMIN)
        self.manager = User.objects.create_user(username="manager", role=User.Role.IT_MANAGER)
        self.other = User.objects.create_user(username="other", role=User.Role.IT_MANAGER)
        self.user = User.objects.create_user(username="employee")
        self.data = dict(first_name="Jan", last_name="Nowak", employment_date=timezone.localdate(),
                         position="Developer", department="IT", is_active=True)
        self.person = Employee.objects.create(user=self.user, it_manager=self.manager, **self.data)
        self.free = Employee.objects.create(**self.data)
        self.license = License.objects.create(
            name="Editor", license_type="PER_USER", validity_period="PERPETUAL",
            seat_limit=5, purchase_date=timezone.localdate(),
        )
        self.client.force_login(self.manager)

    def test_manager_choices_and_filters(self):
        """Ignore inactive managers and prevent self-assignment."""
        self.other.is_active = False
        self.other.save()
        self.assertEqual(list(EmployeeForm().fields["it_manager"].queryset), [self.manager])
        self.assertFalse(EmployeeForm(instance=Employee(user=self.manager)).fields["it_manager"].queryset.exists())
        url = reverse("employees:employee_list")
        for key, expected in (("mine", self.person), (str(self.manager.pk), self.person), ("unassigned", self.free)):
            self.assertEqual(list(self.client.get(url, {"manager": key}).context["page_obj"]), [expected])
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("employees:employee_detail", args=[self.free.pk])).status_code, 404)

    def test_transfer_keeps_licenses_and_changes_both_release_permissions(self):
        """Changing the manager must never consume another seat."""
        edit = reverse("employees:employee_edit", args=[self.person.pk])
        payload = {**self.data, "it_manager": self.other.pk}
        self.assertEqual(self.client.post(edit, payload).status_code, 403)
        assign = reverse("licenses:target_assign", args=["employee", self.person.pk])
        self.client.post(assign, {"license_id": self.license.pk})
        row = self.license.assignments.get()
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(edit, payload).status_code, 302)
        self.client.force_login(self.manager)
        release = reverse("licenses:license_release", args=[self.license.pk, row.pk])
        direct = reverse("licenses:target_release", args=["employee", self.person.pk, row.pk])
        for url in (release, direct):
            self.assertEqual(self.client.post(url, {"confirm": "release"}).status_code, 403)
        self.assertEqual(self.client.post(assign, {"license_id": self.license.pk}).status_code, 403)
        detail = reverse("licenses:license_detail", args=[self.license.pk])
        self.assertNotContains(self.client.get(detail), release)
        self.client.force_login(self.other)
        self.assertContains(self.client.get(detail), release)
        self.client.post(direct, {"confirm": "release"})
        self.assertFalse(self.license.assignments.exists())

    def test_batch_and_account_changes(self):
        """Reject mixed selections and release responsibility on demotion."""
        url = reverse("licenses:license_assign", args=[self.license.pk])
        self.client.post(url, {"employees": [self.person.pk, self.free.pk]})
        self.assertFalse(self.license.assignments.exists())
        self.client.post(url, {"employees": [self.person.pk]})
        self.assertEqual(self.license.assignments.count(), 1)
        self.manager.role = User.Role.EMPLOYEE
        self.manager.save(update_fields=["role"])
        self.person.refresh_from_db()
        self.assertIsNone(self.person.it_manager_id)
        self.client.force_login(self.admin)
        self.client.post(url, {"employees": [self.free.pk]})
        self.assertEqual(self.license.assignments.count(), 2)
