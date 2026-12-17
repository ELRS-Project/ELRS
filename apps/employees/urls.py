from django.urls import path
from . import views


app_name = "employees"

urlpatterns = [
    path("", views.employee_list, name="employee_list"),
    path("create/", views.employee_create, name="employee_create"),
    path("<int:pk>/", views.employee_detail, name="employee_detail"),
    path("<int:pk>/grant-access/", views.employee_grant_access, name="employee_grant_access"),
    path("<int:pk>/edit/", views.employee_edit, name="employee_edit"),
    path("<int:pk>/delete/", views.employee_delete, name="employee_delete"),
]
