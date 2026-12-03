"""People: Farmer, Worker, and User.

Inheritance demonstrated
- Hierarchical / single inheritance:  Entity -> Person -> Farmer / User
- Multiple inheritance:               Worker(Person, Notifiable)
- Method overriding with super()
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from abc import abstractmethod

from .base import Entity, FieldSpec

PHONE = FieldSpec("phone", "Phone", required=False)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "Admin": frozenset({
        "view", "create", "edit", "delete", "export",
        "manage_users", "manage_settings", "manage_finance", "view_audit",
    }),
    "Farm Manager": frozenset({          # day-to-day farm work; no Admin controls
        "view", "create", "edit", "delete", "export",
        "manage_finance",
    }),
    "Worker": frozenset({
        "view", "create", "edit", "export",
    }),
    "Viewer": frozenset({
        "view", "export",
    }),
}


EMPLOYMENT_TYPES = ("Full-time", "Part-time", "Seasonal", "Casual")


class Notifiable:
    """Mixin: anything that can receive a task message."""

    def notification(self, task_title: str) -> str:
        return f"Hello {self.full_name}, you have a new task: {task_title}."


class Person(Entity):
    FIELDS = (
        FieldSpec("full_name", "Full name"),
        PHONE,
        FieldSpec("email", "Email", required=False),
    )

    # explicit getter/setter pair (extra validation on top of the generated ones)
    @property
    def phone(self):
        return self._phone

    @phone.setter
    def phone(self, value):
        value = Entity.coerce(PHONE, value)
        if value and not re.fullmatch(r"\+?[\d\s\-()]{6,20}", value):
            raise ValueError("Phone number looks invalid.")
        self._phone = value

    @property
    @abstractmethod
    def role(self) -> str:
        """Abstract property: each subclass states its role."""

    def summary(self) -> str:
        return f"{self.full_name} ({self.role})"


class Farmer(Person):
    TABLE = "farmers"
    TITLE = "Farmers"
    FIELDS = Person.FIELDS + (
        FieldSpec("farm_name", "Farm name"),
        FieldSpec("location", "Location"),
        FieldSpec("farm_size_ha", "Farm size (ha)", "float", required=False, default=0.0, minimum=0),
        FieldSpec("main_crops", "Main crops", required=False),
        FieldSpec("registered_on", "Registered on", "date", required=False),
        FieldSpec("notes", "Notes", required=False),
    )

    @property
    def role(self) -> str:
        return "Farmer"

    def summary(self) -> str:                       # overriding + super()
        return f"{super().summary()} - {self.farm_name}"


class Worker(Person, Notifiable):
    TABLE = "workers"
    TITLE = "Workers"
    STATUSES = ("Active", "On leave")
    FIELDS = Person.FIELDS + (
        FieldSpec("job_title", "Job title"),
        FieldSpec("daily_wage", "Daily wage", "float", default=0.0, minimum=0),
        FieldSpec("status", "Status", "choice", choices=STATUSES, default="Active"),
        FieldSpec("hire_date", "Hire date", "date", required=False),
        FieldSpec("employment_type", "Employment type", "choice", choices=EMPLOYMENT_TYPES, default="Full-time"),
        FieldSpec("address", "Address", required=False),
        FieldSpec("emergency_contact", "Emergency contact", required=False),
        FieldSpec("skills", "Skills", required=False),
    )

    @property
    def role(self) -> str:
        return self.job_title or "Worker"

    def summary(self) -> str:
        return f"{super().summary()} [{self.status}]"


class User(Person):
    """Authenticated system user with PBKDF2-HMAC-SHA256 hashed password and role."""

    TABLE = "users"
    TITLE = "Users"
    ROLES = ("Admin", "Farm Manager", "Worker", "Viewer")
    HASH_ITERATIONS = 200_000
    FIELDS = (
        FieldSpec("username", "Username"),
    ) + Person.FIELDS + (
        FieldSpec("location", "Location", required=False, default="Kambia, Sierra Leone"),
        FieldSpec("user_role", "Role", "choice", choices=ROLES, default="Worker"),
        FieldSpec("password_hash", "Password hash", hidden=True),
        FieldSpec("is_active", "Active", "bool", default=True),
        FieldSpec("last_login", "Last login", "datetime", required=False),
    )

    @staticmethod
    def hash_password(password: str, salt: str | None = None) -> str:
        """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random salt."""
        if not password or len(password) < 4:
            raise ValueError("Password must be at least 4 characters.")
        salt_hex = salt or secrets.token_hex(16)
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            User.HASH_ITERATIONS,
        )
        return f"pbkdf2_sha256${User.HASH_ITERATIONS}${salt_hex}${dk.hex()}"

    @staticmethod
    def verify_password(password: str, stored_hash: str) -> bool:
        """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
        if not password or not stored_hash:
            return False
        parts = stored_hash.split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return False
        try:
            iterations = int(parts[1])
            salt_bytes = bytes.fromhex(parts[2])
            expected = parts[3]
        except ValueError:
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_bytes, iterations)
        return hmac.compare_digest(dk.hex(), expected)

    def set_password(self, new_password: str) -> None:
        self.password_hash = self.hash_password(new_password)

    def check_password(self, password: str) -> bool:
        return self.verify_password(password, self.password_hash or "")

    def can(self, permission: str) -> bool:
        """Return True if this user's role grants the requested permission."""
        return permission in ROLE_PERMISSIONS.get(self.user_role, frozenset())

    @property
    def role(self) -> str:
        return self.user_role or "Viewer"

    def validate(self) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,60}", self.username or ""):
            raise ValueError("Username must be 3-60 characters (letters, digits, ., _, -).")

    def summary(self) -> str:
        return f"{super().summary()} @{self.username}"
