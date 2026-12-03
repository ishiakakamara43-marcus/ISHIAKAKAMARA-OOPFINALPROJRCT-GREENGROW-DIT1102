"""Data-access layer: one Repository per entity class, plus a Store that groups them.

Records are cached in a dict (id -> object); lists are returned for display.
Every change is written to PostgreSQL first, then reflected in memory.
"""
from __future__ import annotations

from ..models import ALL_ENTITIES, Entity, User
from ..services.audit import AuditService
from .people_schema import PEOPLE_DDL


class Repository:
    def __init__(self, db, entity_cls: type[Entity], store=None):
        self._db = db
        self._store = store
        self._cls = entity_cls
        self._items: dict[int, Entity] = {}
        self._snap: dict[int, tuple] = {}        # last saved field values, so in-place edits still show what changed
        self._cols = [s.name for s in entity_cls.FIELDS]

    # ---- read
    def load(self) -> None:
        rows = self._db.execute(f"SELECT * FROM {self._cls.TABLE} ORDER BY id")
        self._items = {r["id"]: self._cls.from_row(r) for r in rows}
        self._snap = {i: it.to_row() for i, it in self._items.items()}

    def all(self) -> list[Entity]:
        return list(self._items.values())

    def get(self, item_id) -> Entity | None:
        return self._items.get(item_id)

    def find_first(self, predicate) -> Entity | None:
        for item in self._items.values():
            if predicate(item):
                return item
        return None

    def search(self, text: str) -> list[Entity]:
        """Records matching what is typed. Every word must appear somewhere in the record (any order, any case).

        Linked records are searched by the NAME the table shows (a task by its worker's name, a harvest by its
        crop, a climate reading by its greenhouse), not by the hidden id number behind that link.
        """
        terms = (text or "").lower().split()
        if not terms:
            return self.all()
        found = []
        visible = self._cls.visible_fields()
        for item in self._items.values():
            parts = [item.summary()]
            for spec in visible:
                value = getattr(item, spec.name)
                if spec.kind == "ref" and self._store is not None:
                    try:
                        parts.append(self._store.label(spec.ref, value))
                    except Exception:
                        pass
                else:
                    parts.append(Entity.format_value(spec, value))
            blob = " ".join(parts).lower()
            if all(t in blob for t in terms):
                found.append(item)
        return found

    # ---- write
    def add(self, item: Entity) -> Entity:
        if self._store is not None:
            self._store.check_write(self._cls, item)
        item.validate()
        if self._store is not None:
            item.validate_against(self._store)
        cols = ", ".join(self._cols)
        marks = ", ".join(["%s"] * len(self._cols))
        row = self._db.execute(
            f"INSERT INTO {self._cls.TABLE} ({cols}) VALUES ({marks}) RETURNING id", item.to_row()
        )
        item._assign_id(row[0]["id"])
        self._items[item.id] = item
        self._snap[item.id] = item.to_row()
        if self._store is not None:
            self._store.log_change("Added", self._cls, item.id, item.summary(), item.summary())
        return item

    def update(self, item: Entity) -> Entity:
        if self._store is not None:
            self._store.check_write(self._cls, item)
        item.validate()
        if self._store is not None:
            item.validate_against(self._store)
        old_row = self._snap.get(item.id)
        sets = ", ".join(f"{c} = %s" for c in self._cols)
        self._db.execute(
            f"UPDATE {self._cls.TABLE} SET {sets} WHERE id = %s", item.to_row() + (item.id,)
        )
        self._items[item.id] = item
        new_row = item.to_row()
        self._snap[item.id] = new_row
        if self._store is not None:
            diff = self._diff(old_row, new_row)
            if diff is None or diff:                  # "" = nothing visible changed (e.g. last_login only)
                self._store.log_change("Edited", self._cls, item.id, item.summary(), diff or "Record updated")
        return item

    def _diff(self, old_row, new_row) -> str | None:
        """'Field: old → new; ...' for every visible field that changed ('' if none, None if no earlier copy).
        Hidden fields (password hashes) are never written to the log."""
        if old_row is None:
            return None
        parts = []
        for spec, a, b in zip(self._cls.FIELDS, old_row, new_row):
            if spec.hidden or a == b:
                continue
            parts.append(f"{spec.label}: {Entity.format_value(spec, a) or '-'} → {Entity.format_value(spec, b) or '-'}")
        return "; ".join(parts)

    def delete(self, item_id: int) -> None:
        gone = self._items.get(item_id)
        if self._store is not None:
            self._store.check_write(self._cls, gone, deleting=True)
        self._db.execute(f"DELETE FROM {self._cls.TABLE} WHERE id = %s", (item_id,))
        self._items.pop(item_id, None)
        self._snap.pop(item_id, None)
        if self._store is not None and gone is not None:
            self._store.log_change("Deleted", self._cls, item_id, gone.summary(), gone.summary())


class Store:
    """All repositories and application settings in one place."""

    def __init__(self, db):
        self.db = db
        self.repos: dict[type, Repository] = {cls: Repository(db, cls, self) for cls in ALL_ENTITIES}
        self.audit = AuditService(db)
        self.actor: User | None = None     # the signed-in user; set by the main window after login
        self._by_table = {cls.TABLE: repo for cls, repo in self.repos.items()}
        self._settings: dict[str, str] = {}
        self._signatures: dict[str, str] = {}

    # ---- access control + audit trail (enforced here so no screen can bypass it) -------------
    def check_write(self, cls, item, deleting: bool = False) -> None:
        """Only Administrators may change user accounts (anyone may edit their own profile/password)."""
        actor = self.actor
        if cls is User and actor is not None and not actor.can("manage_users"):
            target_id = getattr(item, "id", None)
            if deleting or target_id is None or target_id != actor.id:
                raise PermissionError("Only Administrators can manage user accounts.")

    def log_change(self, action: str, cls, record_id, label: str, details: str) -> None:
        if self.actor is None:
            return
        self.audit.record(self.actor, action, cls.TITLE, record_id, label, details)

    def repo(self, cls: type[Entity]) -> Repository:
        return self.repos[cls]

    def table(self, name: str) -> Repository:
        return self._by_table[name]

    def load_all(self) -> None:
        self.ensure_people_tables()
        for repo in self.repos.values():
            repo.load()
        self.load_settings()
        try:
            self._signatures = self._read_signatures()
        except Exception:
            self._signatures = {}      # first sync() will simply reload everything

    def ensure_people_tables(self) -> None:
        """Create / upgrade the worker-farmer detail columns and attendance / activity tables (idempotent)."""
        try:
            self.db.execute(PEOPLE_DDL)
        except Exception:
            pass       # the tables may already exist, or the connection is a test double; loading will report real problems

    # ---- live synchronisation with PostgreSQL -------------------------------------
    # Charts are drawn from the in-memory cache, so the cache must follow the database:
    # rows added/edited/deleted by this app (including ON DELETE CASCADE / SET NULL side
    # effects) or by anyone else (another app instance, pgAdmin, psql ...).
    def _read_signatures(self) -> dict[str, str]:
        """One cheap content fingerprint per chart-relevant table."""
        sigs: dict[str, str] = {}
        for cls, repo in self.repos.items():
            if cls is User:      # accounts never feed a chart; avoid needless page rebuilds
                continue
            rows = self.db.execute(
                f"SELECT md5(COALESCE(string_agg(t::text, '|' ORDER BY t.id), '')) AS sig "
                f"FROM {cls.TABLE} t"
            )
            sigs[cls.TABLE] = rows[0]["sig"] if rows else ""
        return sigs

    def sync(self) -> set[str]:
        """Reload every table whose rows changed in the database; return their names.

        An empty set means the cache already matches the database. Raises on connection
        errors so callers can decide how to react.
        """
        fresh = self._read_signatures()
        changed = {t for t, sig in fresh.items() if self._signatures.get(t) != sig}
        for table in changed:
            self._by_table[table].load()
        self._signatures = fresh
        return changed

    def load_settings(self) -> dict[str, str]:
        try:
            rows = self.db.execute("SELECT setting_key, setting_value FROM app_settings")
            self._settings = {r["setting_key"]: r["setting_value"] for r in rows}
        except Exception:
            self._settings = {}
        return dict(self._settings)

    def get_setting(self, key: str, default: str = "") -> str:
        return self._settings.get(key, default)

    def set_setting(self, key: str, value: str) -> None:
        val = str(value)
        if self.db is not None:
            self.db.execute(
                "INSERT INTO app_settings (setting_key, setting_value) VALUES (%s, %s) "
                "ON CONFLICT (setting_key) DO UPDATE SET setting_value = EXCLUDED.setting_value",
                (key, val),
            )
        self._settings[key] = val

    def all_settings(self) -> dict[str, str]:
        return dict(self._settings)

    def label(self, table: str, item_id) -> str:
        item = self._by_table[table].get(item_id) if item_id is not None else None
        return item.summary() if item else ""
