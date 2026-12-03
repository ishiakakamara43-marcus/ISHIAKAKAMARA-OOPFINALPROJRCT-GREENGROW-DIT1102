"""Audit trail + notifications.

Every important action (record added / edited / deleted, user-account changes, sign-ins and failed
sign-ins, password changes, settings changes, backups) is written to the `audit_log` table together
with WHO did it, WHAT changed and the exact date and time. The same rows are the system's notifications:
Administrators are alerted instantly and can read, filter and export everything; other users can read
the notifications about their own actions.
"""
from __future__ import annotations

from datetime import datetime

ACTIONS = ("Added", "Edited", "Deleted", "Login", "Logout", "Login failed",
           "Password changed", "Settings changed", "Backup", "Message sent", "Log edited", "Log deleted")
IMPORTANT = frozenset({"Deleted", "Login failed", "Password changed", "Settings changed", "Backup",
                       "Log edited", "Log deleted"})
USER_SECTION = "Users"            # entity title of user accounts: every change there is important

_VERBS = {
    "Added": "added", "Edited": "edited", "Deleted": "deleted", "Login": "signed in",
    "Logout": "signed out", "Login failed": "had a failed sign-in attempt",
    "Password changed": "changed a password", "Settings changed": "changed the settings",
    "Backup": "created a data backup",
    "Message sent": "sent a message", "Log edited": "edited an activity log entry",
    "Log deleted": "deleted activity log entries",
}

AUDIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS audit_log (
    id            SERIAL PRIMARY KEY,
    occurred_at   TIMESTAMP    NOT NULL DEFAULT NOW(),
    actor_username VARCHAR(60) NOT NULL,
    actor_role    VARCHAR(30)  NOT NULL,
    action        VARCHAR(20)  NOT NULL,
    entity_type   VARCHAR(60),
    record_id     INTEGER,
    record_label  VARCHAR(300),
    details       TEXT
);
ALTER TABLE audit_log ADD COLUMN IF NOT EXISTS is_read BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS idx_audit_log_time ON audit_log(occurred_at DESC);
"""


def severity(entry: dict) -> str:
    """'important' (red/amber in the UI) or 'info'."""
    if entry.get("action") in IMPORTANT or (entry.get("entity_type") == USER_SECTION
                                            and entry.get("action") in ("Added", "Edited", "Deleted")):
        return "important"
    return "info"


def describe(entry: dict) -> tuple[str, str, str]:
    """(headline, details, exact timestamp) for one log row, e.g.
    ('manager (Farm Manager) edited Inventory: Urea', 'Quantity: 10 → 4', '2026-11-30 21:35:12')."""
    action = entry.get("action", "")
    head = f"{entry.get('actor_username', '?')} ({entry.get('actor_role', '?')}) {_VERBS.get(action, action.lower())}"
    section, label = entry.get("entity_type") or "", entry.get("record_label") or ""
    if action in ("Added", "Edited", "Deleted") and section:
        head += f" {section}: {label}" if label else f" {section}"
    elif action == "Password changed" and label:
        head += f" ({label})"
    when = entry.get("occurred_at")
    when_s = when.strftime("%Y-%m-%d %H:%M:%S") if hasattr(when, "strftime") else str(when or "")
    return head, entry.get("details") or "", when_s


class AuditService:
    """Writes and reads the audit_log table. Failures here never block the user's real work."""

    def __init__(self, db):
        self.db = db
        self.listeners: list = []          # callables(entry dict) run right after a log row is saved

    def ensure_table(self) -> None:
        try:
            self.db.execute(AUDIT_SCHEMA)
        except Exception:
            pass

    @staticmethod
    def _clip(text, limit: int) -> str | None:
        if text is None:
            return None
        text = str(text)
        return text if len(text) <= limit else text[: limit - 1] + "…"

    def record_event(self, username: str, role: str, action: str, entity_type: str = "",
                     record_id=None, label: str = "", details: str = "") -> dict | None:
        """Save one event and notify listeners. Returns the entry (or None if it could not be saved)."""
        if action not in ACTIONS or not username:
            return None
        entry = {
            "occurred_at": datetime.now().replace(microsecond=0),
            "actor_username": self._clip(username, 60), "actor_role": self._clip(role, 30),
            "action": action, "entity_type": self._clip(entity_type, 60), "record_id": record_id,
            "record_label": self._clip(label, 300), "details": self._clip(details, 2000),
        }
        try:
            self.db.execute(
                "INSERT INTO audit_log (occurred_at, actor_username, actor_role, action, entity_type, "
                "record_id, record_label, details, is_read) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (entry["occurred_at"], entry["actor_username"], entry["actor_role"], action,
                 entry["entity_type"], record_id, entry["record_label"], entry["details"],
                 role == "Admin"),          # an Administrator's own actions are not "unread" news to them
            )
        except Exception:
            return None
        for fn in list(self.listeners):
            try:
                fn(entry)
            except Exception:
                pass
        return entry

    def record(self, actor, action: str, entity_type: str = "", record_id=None,
               label: str = "", details: str = "") -> dict | None:
        """Log an action performed by a signed-in user. Never raises."""
        if actor is None:
            return None
        return self.record_event(actor.username, actor.user_role, action, entity_type, record_id, label, details)

    # ---- reading ---------------------------------------------------------------------------
    def entries(self, viewer, search: str = "", action: str = "", since=None, until=None,
                username: str = "", limit: int = 1000) -> list[dict]:
        """Newest-first rows. Administrators see everyone's; any other user sees only their own."""
        if viewer is None:
            raise PermissionError("Sign in to view notifications.")
        where, params = ["1=1"], []
        if not viewer.can("view_audit"):
            where.append("actor_username = %s")
            params.append(viewer.username)
        elif username:
            where.append("actor_username = %s")
            params.append(username)
        if action:
            where.append("action = %s")
            params.append(action)
        if since is not None:
            where.append("occurred_at >= %s")
            params.append(since)
        if until is not None:
            where.append("occurred_at < %s")
            params.append(until)
        if search.strip():
            where.append("(LOWER(actor_username) LIKE %s OR LOWER(COALESCE(entity_type,'')) LIKE %s "
                         "OR LOWER(COALESCE(record_label,'')) LIKE %s OR LOWER(COALESCE(details,'')) LIKE %s)")
            like = f"%{search.strip().lower()}%"
            params += [like] * 4
        params.append(int(limit))
        return self.db.execute(
            f"SELECT * FROM audit_log WHERE {' AND '.join(where)} ORDER BY occurred_at DESC, id DESC LIMIT %s",
            tuple(params),
        )

    # ---- managing existing entries (Administrators only) ------------------------------------
    def get_entry(self, entry_id: int) -> dict | None:
        rows = self.db.execute("SELECT * FROM audit_log WHERE id = %s", (int(entry_id),))
        return rows[0] if rows else None

    def update_entry(self, viewer, entry_id: int, record_label: str, details: str) -> bool:
        """Edit the Record and Details text of one entry. Who / what / when stay untouched, and the edit is logged."""
        if viewer is None or not viewer.can("view_audit"):
            raise PermissionError("Only Administrators can edit activity log entries.")
        old = self.get_entry(entry_id)
        if old is None:
            return False
        self.db.execute("UPDATE audit_log SET record_label = %s, details = %s WHERE id = %s",
                        (self._clip(record_label, 300), self._clip(details, 2000), int(entry_id)))
        when = old["occurred_at"].strftime("%Y-%m-%d %H:%M:%S") if hasattr(old["occurred_at"], "strftime") else old["occurred_at"]
        self.record(viewer, "Log edited", "Activity log", int(entry_id), old.get("record_label") or "",
                    f"Entry #{entry_id} ({old['action']} by {old['actor_username']} at {when}) was edited")
        return True

    def delete_entries(self, viewer, entry_ids) -> int:
        """Permanently remove entries. The removal itself is logged, so it never happens silently."""
        if viewer is None or not viewer.can("view_audit"):
            raise PermissionError("Only Administrators can delete activity log entries.")
        ids = sorted({int(i) for i in entry_ids})
        if not ids:
            return 0
        rows = [self.get_entry(i) for i in ids]
        rows = [r for r in rows if r]
        if not rows:
            return 0
        self.db.execute("DELETE FROM audit_log WHERE id = ANY(%s)", (ids,))
        left = {r["id"] for r in self.db.execute("SELECT id FROM audit_log WHERE id = ANY(%s)", (ids,))}
        if left:                                   # never claim a deletion that the database did not carry out
            raise RuntimeError(f"{len(left)} entr{'y was' if len(left) == 1 else 'ies were'} not removed from the database.")
        first = rows[0]
        label = f"{len(rows)} entr{'y' if len(rows) == 1 else 'ies'}"
        detail = (f"Removed {label}: " + "; ".join(f"#{r['id']} {r['action']} by {r['actor_username']}" for r in rows[:5])
                  + (f" and {len(rows) - 5} more" if len(rows) > 5 else ""))
        self.record(viewer, "Log deleted", "Activity log", first["id"] if len(rows) == 1 else None, label, detail)
        return len(rows)

    def usernames(self, viewer) -> list[str]:
        if viewer is None or not viewer.can("view_audit"):
            return []
        rows = self.db.execute("SELECT DISTINCT actor_username FROM audit_log ORDER BY actor_username")
        return [r["actor_username"] for r in rows]

    def latest_id(self) -> int:
        try:
            rows = self.db.execute("SELECT COALESCE(MAX(id), 0) AS m FROM audit_log")
            return int(rows[0]["m"]) if rows else 0
        except Exception:
            return 0

    def new_since(self, viewer, last_id: int) -> list[dict]:
        """Rows with id > last_id (oldest first) that this viewer may see. Used for instant alerts."""
        if viewer is None or not viewer.can("view_audit"):
            return []
        return self.db.execute("SELECT * FROM audit_log WHERE id > %s ORDER BY id", (int(last_id),))

    def unread_count(self, viewer) -> int:
        if viewer is None or not viewer.can("view_audit"):
            return 0
        try:
            rows = self.db.execute("SELECT COUNT(*) AS n FROM audit_log WHERE NOT is_read")
            return int(rows[0]["n"]) if rows else 0
        except Exception:
            return 0

    def mark_all_read(self, viewer) -> None:
        if viewer is not None and viewer.can("view_audit"):
            try:
                self.db.execute("UPDATE audit_log SET is_read = TRUE WHERE NOT is_read")
            except Exception:
                pass
