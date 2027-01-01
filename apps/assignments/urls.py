from django.urls import path
from apps.assignments import views

app_name = "assignments"

urlpatterns = [
    path("", views.assignment_list, name="assignment_list"),
    path("new/", views.assignment_create_view, name="assignment_create"),
    path("<int:pk>/return/", views.assignment_return_view, name="assignment_return"),
    path("<int:pk>/", views.assignment_detail_view, name="assignment_detail"),
    path("asset/<int:asset_pk>/history/", views.asset_assignment_history, name="asset_assignment_history"),
    path("employee/<int:employee_pk>/history/", views.employee_assignment_history, name="employee_assignment_history"),
]