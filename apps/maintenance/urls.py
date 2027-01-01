from django.urls import path

from apps.maintenance import views

app_name = "maintenance"

urlpatterns = [
    path("", views.maintenance_list, name="maintenance_list"),
    path("new/", views.maintenance_create_view, name="maintenance_create"),
    path("asset/<int:asset_pk>/history/", views.asset_maintenance_history, name="asset_maintenance_history"),
    path("<int:pk>/", views.maintenance_detail_view, name="maintenance_detail"),
    path("<int:pk>/start/", views.maintenance_start_view, name="maintenance_start"),
    path("<int:pk>/complete/", views.maintenance_complete_view, name="maintenance_complete"),
]
