from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Custom User model extending Django's AbstractUser to support
    role-based access control (RBAC) across the ELRS system.
    """
    class Role(models.TextChoices):
        SUPERUSER = 'SUPERUSER', 'Superuser'
        ADMIN = 'ADMIN', 'Administrator'
        IT_MANAGER = 'IT_MANAGER', 'IT Manager'
        EMPLOYEE = 'EMPLOYEE', 'Employee'

    role = models.CharField(
        max_length=15,
        choices=Role.choices,
        default=Role.EMPLOYEE,
        verbose_name="System role"
    )
    must_change_password = models.BooleanField(
        default=False,
        help_text="Forces the user to set a new password upon next login."
    )
    temporary_password = models.CharField(
        max_length=128,
        blank=True,
        null=True,
        help_text="Stores the active temporary password until the user sets their own."
    )

    def save(self, *args, **kwargs):
        """
        Enforce that technical superuser accounts always hold the SUPERUSER role
        without personal name data, and prevent assigning SUPERUSER to regular accounts.
        """
        if self.is_superuser:
            self.role = self.Role.SUPERUSER
            self.first_name = ''
            self.last_name = ''
        elif self.role == self.Role.SUPERUSER:
            raise ValueError("Superuser role can only be granted to accounts created with is_superuser=True.")
        super().save(*args, **kwargs)

    @property
    def is_admin(self):
        """Check if the user has full Administrator privileges."""
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_it_manager(self):
        """Check if the user has IT Manager or higher privileges."""
        return self.role in (self.Role.ADMIN, self.Role.IT_MANAGER) or self.is_superuser

    def can_edit_user(self, target_user) -> bool:
        """
        Determine whether this user is allowed to edit target_user's personal data:
        - Technical Superuser accounts do not hold personal data and cannot be edited.
        - Superusers can edit any regular account (Admins, IT Managers, Employees).
        - Administrators can edit themselves, IT Managers, and Employees (not other Admins).
        """
        if target_user.is_superuser:
            return False
        if self.is_superuser:
            return True
        if self == target_user:
            return True
        if self.role == self.Role.ADMIN:
            return target_user.role in {self.Role.IT_MANAGER, self.Role.EMPLOYEE}
        return False

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"