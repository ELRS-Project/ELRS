from django.urls import path
from apps.dashboard.views import DashboardView
from .views import (
    CustomLoginView,
    CustomLogoutView,
    CustomPasswordChangeView,
    UserListView,
    UserCreateView,
    UserShowTempPasswordView,
    UserResetPasswordView,
    UserRoleUpdateView,
    UserToggleActiveView,
    UserUpdateView,
)

app_name = "accounts"

urlpatterns = [
    path('', DashboardView.as_view(), name='dashboard'),
    path('login/', CustomLoginView.as_view(), name='login'),
    path('logout/', CustomLogoutView.as_view(), name='logout'),
    path('password-change/', CustomPasswordChangeView.as_view(), name='password_change'),
    path('users/', UserListView.as_view(), name='user_list'),
    path('users/create/', UserCreateView.as_view(), name='user_create'),
    path('users/<int:pk>/temp-password/', UserShowTempPasswordView.as_view(), name='user_temp_password'),
    path('users/<int:pk>/reset-password/', UserResetPasswordView.as_view(), name='user_reset_password'),
    path('users/<int:pk>/role/', UserRoleUpdateView.as_view(), name='user_role_update'),
    path('users/<int:pk>/toggle-active/', UserToggleActiveView.as_view(), name='user_toggle_active'),
    path('users/<int:pk>/edit/', UserUpdateView.as_view(), name='user_edit'),
]
