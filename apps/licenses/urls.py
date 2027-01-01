from django.urls import path

from . import views
from .models import LicenseRenewal


app_name = "licenses"

urlpatterns = [
    path("", views.license_list, name="license_list"),
    path("create/", views.license_create, name="license_create"),
    path("<int:pk>/", views.license_detail, name="license_detail"),
    path("<int:pk>/edit/", views.license_edit, name="license_edit"),
    path("<int:pk>/renew/", views.license_renew, name="license_renew"),
    path("<int:pk>/change-limit/", views.license_change,
         {"action": LicenseRenewal.ActionType.LIMIT_CHANGE}, name="license_change_limit"),
    path("<int:pk>/renewals/<int:renewal_pk>/correct/", views.license_change,
         {"action": LicenseRenewal.ActionType.CORRECTION}, name="license_correct_renewal"),
    path("<int:pk>/renewals/<int:renewal_pk>/undo/", views.license_change,
         {"action": LicenseRenewal.ActionType.CANCELLATION}, name="license_undo_renewal"),
    path("<int:pk>/delete/", views.license_delete, name="license_delete"),
    path("<int:pk>/assign/", views.license_assign, name="license_assign"),
    path("<int:pk>/release/<int:assignment_pk>/", views.license_release, name="license_release"),
    path("<str:kind>/<int:pk>/assign/", views.target_assign, name="target_assign"),
    path("<str:kind>/<int:pk>/release/<int:assignment_pk>/", views.target_release, name="target_release"),
]
