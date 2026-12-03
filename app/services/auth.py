"""Authentication and role-based user management service (PBKDF2-HMAC-SHA256)."""
from __future__ import annotations

import time
from datetime import datetime

from ..models import User

# Login-screen choice -> stored role
LOGIN_ROLES = {"Admin": "Admin", "Manager": "Farm Manager"}
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 60
_DUMMY_HASH = User.hash_password("not-a-real-password")   # equalises timing for unknown usernames


DEFAULT_USERS = (
    ("admin", "Ishiaka Kamara", "+23278123456", "ishiaka.kamara@greengrow.com", "Kambia, Sierra Leone", "Admin", "admin123"),
    ("manager", "Mohamed Bangura", "+23277222222", "manager@greengrow.com", "Freetown, Sierra Leone", "Farm Manager", "manager123"),
    ("worker", "Aminata Sesay", "+23276111111", "aminata.sesay@greengrow.com", "Port Loko, Sierra Leone", "Worker", "worker123"),
    ("viewer", "Fatmata Koroma", "+23279987654", "viewer@greengrow.com", "Bo, Sierra Leone", "Viewer", "viewer123"),
)


class AuthService:
    """Authenticates users against the User repository and enforces role rules."""

    def __init__(self, store):
        self.store = store
        self._failures: dict[str, tuple[int, float]] = {}   # identifier -> (count, locked_until)

    def _repo(self):
        return self.store.repo(User)

    def ensure_default_users(self) -> int:
        """Seed default hashed accounts if the users table is empty; otherwise make sure the
        'manager' account exists (an existing account is never changed). Returns count added."""
        repo = self._repo()
        existing = bool(repo.all())
        added = 0
        for username, full_name, phone, email, location, role, password in DEFAULT_USERS:
            if existing and username != "manager":
                continue
            if existing and (self.find_user(username) or self.find_user(email)):
                continue
            repo.add(User(
                username=username,
                full_name=full_name,
                phone=phone,
                email=email,
                location=location,
                user_role=role,
                password_hash=User.hash_password(password),
                is_active=True,
                last_login=None,
            ))
            added += 1
        return added

    def find_user(self, identifier: str) -> User | None:
        ident = (identifier or "").strip().lower()
        if not ident:
            return None
        return self._repo().find_first(
            lambda u: (u.username or "").lower() == ident or (u.email or "").lower() == ident
        )

    def authenticate(self, identifier: str, password: str, role: str | None = None) -> User:
        """Validate credentials AND the chosen login role ('Admin' or 'Manager').

        Raises ValueError on failure. The message never reveals whether the username, password
        or role was the wrong part, and repeated failures lock that username for a short time.
        """
        ident = (identifier or "").strip().lower()
        if not ident or not password:
            raise ValueError("Please enter both username/email and password.")
        if role is not None and role not in LOGIN_ROLES:
            raise ValueError("Please select Admin or Manager.")
        count, locked_until = self._failures.get(ident, (0, 0.0))
        if locked_until > time.monotonic():
            raise ValueError(f"Too many failed attempts. Try again in {int(locked_until - time.monotonic()) + 1} seconds.")

        user = self.find_user(ident)
        if user is not None:
            ok = user.check_password(password)
        else:
            User.verify_password(password, _DUMMY_HASH)
            ok = False
        if ok and role is not None and user.user_role != LOGIN_ROLES[role]:
            ok = False
        if not ok:
            count += 1
            locked = time.monotonic() + LOCKOUT_SECONDS if count >= MAX_FAILED_ATTEMPTS else 0.0
            if user is not None:      # only real accounts are logged, so strangers cannot flood the log
                self.store.audit.record_event(
                    user.username, user.user_role, "Login failed", "Session", user.id, user.username,
                    f"Wrong password or role (attempt {count})" + (f"; account locked for {LOCKOUT_SECONDS}s" if locked else ""))
            self._failures[ident] = (0 if locked else count, locked)
            raise ValueError("Invalid username/email, password or role.")
        if not user.is_active:
            raise ValueError("This user account is disabled. Contact your administrator.")
        self._failures.pop(ident, None)
        user.last_login = datetime.now().replace(second=0, microsecond=0)
        try:
            self._repo().update(user)
        except Exception:
            pass
        return user

    def create_user(
        self,
        username: str,
        full_name: str,
        password: str,
        user_role: str = "Worker",
        email: str | None = None,
        phone: str | None = None,
        location: str | None = "Kambia, Sierra Leone",
        is_active: bool = True,
    ) -> User:
        if self.find_user(username):
            raise ValueError(f"Username '{username}' is already taken.")
        if email and self.find_user(email):
            raise ValueError(f"Email '{email}' is already registered.")
        user = User(
            username=username,
            full_name=full_name,
            phone=phone,
            email=email,
            location=location,
            user_role=user_role,
            password_hash=User.hash_password(password),
            is_active=is_active,
            last_login=None,
        )
        return self._repo().add(user)

    def change_password(self, user: User, current_password: str, new_password: str, confirm_password: str) -> None:
        if not user.check_password(current_password):
            raise ValueError("Current password is incorrect.")
        if new_password != confirm_password:
            raise ValueError("New password and confirmation do not match.")
        if new_password == current_password:
            raise ValueError("New password must differ from the current password.")
        user.set_password(new_password)
        self._repo().update(user)
        self.store.audit.record(user, "Password changed", "Users", user.id, user.username, "Own password changed")

    def reset_password(self, target_user: User, new_password: str, acting_user: User | None = None) -> None:
        if acting_user is not None and not acting_user.can("manage_users") and acting_user.id != target_user.id:
            raise PermissionError("Only Administrators can reset other users' passwords.")
        target_user.set_password(new_password)
        self._repo().update(target_user)
        self.store.audit.record(getattr(self.store, "actor", None), "Password changed", "Users",
                                target_user.id, target_user.username, "Password reset")

    def update_profile(
        self,
        user: User,
        full_name: str,
        email: str | None,
        phone: str | None,
        location: str | None,
    ) -> User:
        user.full_name = full_name
        user.email = email
        user.phone = phone
        user.location = location
        return self._repo().update(user)

    def delete_user(self, acting_user: User, target_user_id: int) -> None:
        if not acting_user.can("manage_users"):
            raise PermissionError("Only Administrators can delete user accounts.")
        if acting_user.id == target_user_id:
            raise ValueError("You cannot delete your own active account.")
        target = self._repo().get(target_user_id)
        if target is None:
            return
        if target.user_role == "Admin":
            admins = [u for u in self._repo().all() if u.user_role == "Admin" and u.is_active]
            if len(admins) <= 1:
                raise ValueError("Cannot delete the last active Administrator account.")
        self._repo().delete(target_user_id)
