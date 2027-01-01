from django.urls import path

from . import views

app_name = "assets"

urlpatterns = [
    path("categories/", views.category_list, name="category_list"),
    path("categories/create/", views.category_create, name="category_create"),
    path("categories/<int:pk>/edit/", views.category_edit, name="category_edit"),
    path("categories/<int:pk>/delete/", views.category_delete, name="category_delete",),
    path("equipment/", views.asset_list, name="asset_list"),
    path("equipment/create/", views.asset_create, name="asset_create"),
    path("equipment/<int:pk>/", views.asset_detail, name="asset_detail"),
    path("equipment/<int:pk>/edit/", views.asset_edit, name="asset_edit"),
    path("equipment/<int:pk>/delete/", views.asset_delete, name="asset_delete"),
    path("equipment/<int:pk>/history/", views.asset_history, name="asset_history"),
]
