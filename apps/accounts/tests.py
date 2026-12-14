import pytest
from django.urls import reverse
from apps.accounts.models import User


@pytest.mark.django_db
def test_dashboard_redirects_anonymous_user(client):
    """Ensure unauthenticated users are redirected to the login page."""
    response = client.get(reverse('accounts:dashboard'))
    assert response.status_code == 302
    assert reverse('accounts:login') in response.url


@pytest.mark.django_db
def test_user_roles_properties():
    """Verify role hierarchy properties (is_admin, is_it_manager) for all user roles."""
    admin_user = User.objects.create_user(username='admin1', password='Password1!', role=User.Role.ADMIN)
    manager_user = User.objects.create_user(username='mgr1', password='Password1!', role=User.Role.IT_MANAGER)
    emp_user = User.objects.create_user(username='emp1', password='Password1!', role=User.Role.EMPLOYEE)

    assert admin_user.is_admin is True
    assert admin_user.is_it_manager is True

    assert manager_user.is_admin is False
    assert manager_user.is_it_manager is True

    assert emp_user.is_admin is False
    assert emp_user.is_it_manager is False


@pytest.mark.django_db
def test_login_success(client):
    """Verify that valid credentials log the user in and redirect to the dashboard."""
    User.objects.create_user(username='janek', password='SecretPassword1!')
    response = client.post(reverse('accounts:login'), {'username': 'janek', 'password': 'SecretPassword1!'})
    assert response.status_code == 302
    assert response.url == reverse('accounts:dashboard')


@pytest.mark.django_db
def test_user_management_access_control(client):
    """Ensure only ADMIN users can access the user management list."""
    emp = User.objects.create_user(username='emp', password='Password1!', role=User.Role.EMPLOYEE)
    mgr = User.objects.create_user(username='mgr', password='Password1!', role=User.Role.IT_MANAGER)
    admin = User.objects.create_user(username='adm', password='Password1!', role=User.Role.ADMIN)

    client.force_login(emp)
    assert client.get(reverse('accounts:user_list')).status_code == 403

    client.force_login(mgr)
    assert client.get(reverse('accounts:user_list')).status_code == 403

    client.force_login(admin)
    assert client.get(reverse('accounts:user_list')).status_code == 200


@pytest.mark.django_db
def test_admin_can_toggle_user_active_status(client):
    """Verify soft-delete deactivation and reactivation of a regular user."""
    admin = User.objects.create_user(username='adm', password='Password1!', role=User.Role.ADMIN)
    target = User.objects.create_user(username='worker', password='Password1!', role=User.Role.EMPLOYEE)

    client.force_login(admin)

    response = client.post(reverse('accounts:user_toggle_active', kwargs={'pk': target.pk}))
    assert response.status_code == 302
    target.refresh_from_db()
    assert target.is_active is False

    client.post(reverse('accounts:user_toggle_active', kwargs={'pk': target.pk}))
    target.refresh_from_db()
    assert target.is_active is True


@pytest.mark.django_db
def test_cannot_deactivate_last_active_admin(client):
    """Ensure the system prevents deactivating the only active administrator."""
    admin = User.objects.create_user(username='only_admin', password='Password1!', role=User.Role.ADMIN)
    other_admin = User.objects.create_user(username='second_admin', password='Password1!', role=User.Role.ADMIN)

    client.force_login(admin)

    client.post(reverse('accounts:user_toggle_active', kwargs={'pk': other_admin.pk}))
    other_admin.refresh_from_db()
    assert other_admin.is_active is False

@pytest.mark.django_db
def test_cannot_deactivate_last_active_admin(client):
    """Ensure the system prevents deactivating the only active administrator and shows an error message."""
    admin = User.objects.create_user(username='only_admin', password='Password1!', role=User.Role.ADMIN)
    other_admin = User.objects.create_user(username='second_admin', password='Password1!', role=User.Role.ADMIN)

    client.force_login(admin)

    client.post(reverse('accounts:user_toggle_active', kwargs={'pk': other_admin.pk}))
    other_admin.refresh_from_db()
    assert other_admin.is_active is False

    other_admin.is_active = True
    other_admin.save()
    other_admin.role = User.Role.EMPLOYEE
    other_admin.save()

    superuser = User.objects.create_superuser(username='super', password='Password1!', email='s@example.com')
    superuser.role = User.Role.EMPLOYEE  
    superuser.save()

    client.force_login(superuser)
    response = client.post(reverse('accounts:user_toggle_active', kwargs={'pk': admin.pk}), follow=True)

    admin.refresh_from_db()
    assert admin.is_active is True
    assert b"Cannot deactivate the last active administrator." in response.content