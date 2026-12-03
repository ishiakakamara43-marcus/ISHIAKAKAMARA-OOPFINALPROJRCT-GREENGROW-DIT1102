"""Alerts behind the bell: what they are, and which ones each user has read, kept or deleted.

An alert is worked out from the live records (low stock, tasks due, overdue events) so it can never be out of date.
What a person did with it is saved per user in the ``alert_states`` table:

    read     opened and read
    kept     opened and deliberately kept (it stays in the list until the person deletes it)
    deleted  removed from the person's list for good (never shown again, also after a restart)

If the database cannot be written the state is held in memory for the session, so the bell never raises an error.
Alerts deleted with the older bell (the shared ``dismissed_alerts`` setting) stay deleted.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

READ, KEPT, DELETED = "read", "kept", "deleted"

DDL = """
CREATE TABLE IF NOT EXISTS alert_states (
    username   VARCHAR(60)  NOT NULL,
    alert_key  VARCHAR(120) NOT NULL,
    state      VARCHAR(10)  NOT NULL CHECK (state IN ('read','kept','deleted')),
    updated_at TIMESTAMP    NOT NULL DEFAULT NOW(),
    PRIMARY KEY (username, alert_key)
);
"""


@dataclass
class Alert:
    key: str
    kind: str                 # "Low Stock" | "Task Due" | "Overdue Event"
    text: str                 # the one-line wording shown in the list
    module: str               # sidebar page that holds the record
    details: list[tuple[str, str]] = field(default_factory=list)


def _fmt(value) -> str:
    if value is None or value == "":
        return "-"
    if isinstance(value, date):
        return f"{value:%d %b %Y}"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def collect_alerts(store, today: date | None = None) -> list[Alert]:
    """Every current alert (before any per-user deletion), in the same wording the bell has always used."""
    from ..models import CalendarEvent, InventoryItem, Task
    today = today or date.today()
    found: list[Alert] = []
    for i in store.repo(InventoryItem).all():
        if i.is_low_stock():
            found.append(Alert(
                f"stock:{getattr(i, 'id', i.name)}", "Low Stock",
                f"Low Stock: {i.name} ({i.quantity:g} {i.unit} left)", "Inventory",
                [("Item", i.name), ("Category", i.category), ("In stock", f"{i.quantity:g} {i.unit}"),
                 ("Reorder level", f"{i.reorder_level:g} {i.unit}"), ("Status", i.status),
                 ("Expiry date", _fmt(i.expiry_date))]))
    for t in store.repo(Task).all():
        if t.status != "Done" and t.due_date <= today:
            try:
                who = store.label("workers", t.worker_id) or "Unassigned"
            except Exception:
                who = "Unassigned"
            late = (today - t.due_date).days
            when = "Due today" if late == 0 else f"{late} day{'s' if late != 1 else ''} overdue"
            found.append(Alert(
                f"task:{getattr(t, 'id', t.title)}", "Task Due",
                f"Task Due: {t.title} ({t.due_date:%d %b})", "Tasks",
                [("Task", t.title), ("Category", t.category), ("Location", t.location),
                 ("Due date", _fmt(t.due_date)), ("Timing", when), ("Status", t.status), ("Assigned to", who)]))
    for e in store.repo(CalendarEvent).all():
        if e.is_overdue(today):
            found.append(Alert(
                f"event:{getattr(e, 'id', e.title)}", "Overdue Event",
                f"Overdue Event: {e.title} ({e.event_date:%d %b})", "Calendar",
                [("Event", e.title), ("Category", e.category), ("Location", _fmt(e.location)),
                 ("Date", _fmt(e.event_date)), ("Time", _fmt(e.event_time)), ("Priority", e.priority),
                 ("Status", e.status), ("Notes", _fmt(e.notes))]))
    return found


class AlertCenter:
    """Alerts for one signed-in user, with their read / kept / deleted state."""

    def __init__(self, store, username: str):
        self.store = store
        self.username = username
        self._states: dict[str, str] = {}
        self._legacy: set[str] = set()
        self._db_ok = store.db is not None
        self.reload()

    # ---- state storage -------------------------------------------------------------------
    def reload(self) -> None:
        self._db_ok = self.store.db is not None      # try the database again each time the bell is opened
        raw = ""
        try:
            raw = self.store.get_setting("dismissed_alerts", "") or ""
        except Exception:
            pass
        self._legacy = {k for k in raw.split("|") if k}
        if not self._db_ok:
            return
        try:
            self.store.db.execute(DDL)
            rows = self.store.db.execute(
                "SELECT alert_key, state FROM alert_states WHERE username = %s", (self.username,))
            self._states = {r["alert_key"]: r["state"] for r in rows}
        except Exception:
            self._db_ok = False            # keep working in memory; never interrupt the person

    def _write(self, key: str, state: str | None) -> None:
        if state is None:
            self.store.db.execute("DELETE FROM alert_states WHERE username = %s AND alert_key = %s",
                                  (self.username, key))
        else:
            self.store.db.execute(
                "INSERT INTO alert_states (username, alert_key, state) VALUES (%s, %s, %s) "
                "ON CONFLICT (username, alert_key) DO UPDATE SET state = EXCLUDED.state, updated_at = NOW()",
                (self.username, key[:120], state))

    def _save(self, key: str, state: str | None) -> None:
        if state is None:
            self._states.pop(key, None)
        else:
            self._states[key] = state
        if self.store.db is None:
            return
        try:
            self._write(key, state)
        except Exception:
            try:                               # the table may not exist yet: create it and write once more
                self.store.db.execute(DDL)
                self._write(key, state)
                self._db_ok = True
            except Exception:
                self._db_ok = False            # last resort: kept for this session only

    # ---- queries -------------------------------------------------------------------------
    def state(self, key: str) -> str:
        if key in self._legacy:
            return DELETED
        return self._states.get(key, "")

    def alerts(self) -> list[Alert]:
        """Alerts still in this user's list (kept ones included, deleted ones removed)."""
        current = collect_alerts(self.store)
        self._prune({a.key for a in current})
        return [a for a in current if self.state(a.key) != DELETED]

    def unread_count(self) -> int:
        return sum(1 for a in self.alerts() if self.state(a.key) == "")

    def is_unread(self, key: str) -> bool:
        return self.state(key) == ""

    def is_kept(self, key: str) -> bool:
        return self.state(key) == KEPT

    def _prune(self, live: set[str]) -> None:
        """Forget read / kept marks of alerts that no longer exist.  Deleted alerts are never forgotten: once a
        notification is deleted it stays deleted, also after the application is restarted."""
        for key in [k for k, s in self._states.items() if k not in live and s != DELETED]:
            self._save(key, None)

    # ---- actions -------------------------------------------------------------------------
    def mark_read(self, key: str) -> None:
        if self.state(key) == "":
            self._save(key, READ)

    def keep(self, key: str) -> None:
        if self.state(key) != DELETED:
            self._save(key, KEPT)

    def unkeep(self, key: str) -> None:
        if self.state(key) == KEPT:
            self._save(key, READ)

    def delete(self, key: str) -> None:
        self._save(key, DELETED)

    def delete_many(self, keys) -> None:
        for k in list(keys):
            self.delete(k)

    def delete_all_not_kept(self) -> int:
        keys = [a.key for a in self.alerts() if self.state(a.key) != KEPT]
        self.delete_many(keys)
        return len(keys)
