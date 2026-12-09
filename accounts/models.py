from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models

# enum (value, label)


class UserRole(models.TextChoices):
    CUSTOMER = "customer", "Customer"
    ADMIN = "admin", "Admin"

# enum (value, label)


class UserStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"

# for running the command createsuperuser


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, name, phone, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required.")
        user = self.model(email=email, name=name, phone=phone, **extra_fields)
        # hashes the password (PBKDF2-SHA256 by default)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, name, phone, password=None, **extra_fields):
        extra_fields.setdefault("role", UserRole.ADMIN)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(email, name, phone, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Replaces the desktop app's `users` table (customers and admins)."""

    name = models.CharField(max_length=150)
    email = models.EmailField(unique=True)
    # E.164, e.g. +201012345678
    phone = models.CharField(max_length=20, unique=True)
    role = models.CharField(
        max_length=10, choices=UserRole.choices, default=UserRole.CUSTOMER)
    status = models.CharField(
        max_length=10, choices=UserStatus.choices, default=UserStatus.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name", "phone"]

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["role", "status"])]

    # Django expects these two flags; we derive them from our own fields.
    @property
    def is_active(self):
        return self.status == UserStatus.ACTIVE

    @property
    def is_staff(self):
        return self.role == UserRole.ADMIN

    def save(self, *args, **kwargs):
        self.email = self.email.strip().lower()  # emails are case-insensitive
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} <{self.email}>"
