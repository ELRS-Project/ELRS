from django.contrib import admin
from django.urls import include, path

from . import views

urlpatterns = [
    path('', include('apps.accounts.urls')),
    #path("", views.dashboard, name="dashboard"),
    path('admin/', admin.site.urls),
    path("employees/", include("apps.employees.urls")),
    path("licenses/", include("apps.licenses.urls")),
    #path("accounts/", include("apps.accounts.urls")),
    path("assets/", include("apps.assets.urls")),
    path("assignments/", include("apps.assignments.urls")),
    path("maintenance/", include("apps.maintenance.urls")),
]
