from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("apps.dashboard.urls")),
    path("", include("apps.accounts.urls")),
    path("admin/", admin.site.urls),
    path("employees/", include("apps.employees.urls")),
    path("licenses/", include("apps.licenses.urls")),
    path("assets/", include("apps.assets.urls")),
    path("assignments/", include("apps.assignments.urls")),
    path("maintenance/", include("apps.maintenance.urls")),
]
