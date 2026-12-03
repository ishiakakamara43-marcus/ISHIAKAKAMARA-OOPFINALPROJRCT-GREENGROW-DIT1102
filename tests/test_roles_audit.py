"""Role-based login, Manager restrictions and the Manager audit trail."""
import re
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.repository import Store  # noqa: E402
from app.models import Crop, InventoryItem, User  # noqa: E402
from app.services import auth as auth_mod  # noqa: E402
from app.services.auth import AuthService  # noqa: E402


class FakeDB:
    def __init__(self):
        self.tables, self.audit, self.next_id = {}, [], 1

    def execute(self, sql, params=None):
        sql = " ".join(sql.split())
        if sql.startswith("INSERT INTO audit_log"):
            self.audit.append(params)
            return []
        if sql.startswith("INSERT INTO"):
            t = re.search(r"INTO (\w+)", sql).group(1)
            cols = [c.strip() for c in re.search(r"\((.*?)\) VALUES", sql).group(1).split(",")]
            row = dict(zip(cols, params)); row["id"] = self.next_id; self.next_id += 1
            self.tables.setdefault(t, []).append(row)
            return [{"id": row["id"]}]
        if sql.startswith("UPDATE") or sql.startswith("DELETE"):
            return []
        if sql.startswith("SELECT * FROM"):
            return [dict(r) for r in self.tables.get(re.search(r"FROM (\w+)", sql).group(1), [])]
        return []


def make():
    db = FakeDB()
    store = Store(db)
    auth = AuthService(store)
    auth.ensure_default_users()
    return db, store, auth


class RoleLogin(unittest.TestCase):
    def test_role_and_credentials(self):
        _, _, a = make()
        self.assertEqual(a.authenticate("manager", "manager123", "Manager").user_role, "Farm Manager")
        self.assertEqual(a.authenticate("admin", "admin123", "Admin").user_role, "Admin")
        for ident, pw, role in (("manager", "manager123", "Admin"), ("admin", "admin123", "Manager"),
                                ("manager", "wrong", "Manager"), ("nobody", "x1234", "Admin")):
            with self.assertRaises(ValueError):
                a.authenticate(ident, pw, role)

    def test_lockout(self):
        _, _, a = make()
        for _ in range(auth_mod.MAX_FAILED_ATTEMPTS):
            with self.assertRaises(ValueError):
                a.authenticate("manager", "bad-password", "Manager")
        with self.assertRaises(ValueError) as ctx:
            a.authenticate("manager", "manager123", "Manager")
        self.assertIn("Too many", str(ctx.exception))

    def test_manager_added_to_existing_db(self):
        db, store, a = make()
        db.tables["users"] = [r for r in db.tables["users"] if r["username"] != "manager"]
        store.repo(User).load()
        self.assertEqual(a.ensure_default_users(), 1)


class Restrictions(unittest.TestCase):
    def test_manager_permissions(self):
        _, store, a = make()
        m, ad = a.find_user("manager"), a.find_user("admin")
        for perm in ("manage_users", "manage_settings", "view_audit"):
            self.assertFalse(m.can(perm)); self.assertTrue(ad.can(perm))
        self.assertTrue(m.can("create") and m.can("edit") and m.can("delete"))

    def test_manager_cannot_touch_accounts(self):
        _, store, a = make()
        store.actor = a.find_user("manager")
        with self.assertRaises(PermissionError):
            a.create_user("evil", "Evil", "pass1234", "Admin")
        with self.assertRaises(PermissionError):
            store.repo(User).delete(a.find_user("worker").id)
        with self.assertRaises(PermissionError):
            store.repo(User).update(a.find_user("admin"))
        store.actor = a.find_user("admin")
        a.create_user("newbie", "New Bie", "pass1234")   # Admin may

    def test_log_scope(self):
        db, store, a = make()
        sqls = []
        orig = db.execute
        db.execute = lambda sql, params=None: (sqls.append((sql, params)), orig(sql, params))[1]
        store.audit.entries(a.find_user("manager"), username="admin")      # non-admin: forced to own rows
        self.assertIn("actor_username = %s", sqls[-1][0]); self.assertEqual(sqls[-1][1][0], "manager")
        store.audit.entries(a.find_user("admin"))
        self.assertNotIn("actor_username = %s", sqls[-1][0])
        self.assertEqual(store.audit.new_since(a.find_user("manager"), 0), [])


class AuditTrail(unittest.TestCase):
    def test_manager_add_edit_delete_logged(self):
        db, store, a = make()
        store.actor = a.find_user("manager")
        repo = store.repo(InventoryItem)
        item = repo.add(InventoryItem(name="Urea", quantity=10))
        edited = InventoryItem(id=item.id, name="Urea", quantity=4)
        repo.update(edited)
        repo.delete(item.id)
        self.assertEqual([r[3] for r in db.audit], ["Added", "Edited", "Deleted"])
        self.assertIn("Quantity: 10.00 → 4.00", db.audit[1][7])
        self.assertTrue(all(isinstance(r[0], datetime) and r[1] == "manager" for r in db.audit))

    def test_everyone_is_logged_with_who_what_when(self):
        db, store, a = make()
        heard = []
        store.audit.listeners.append(heard.append)
        store.actor = a.find_user("admin")
        store.log_change("Edited", Crop, 1, "Tomato", "Qty: 1 → 2")
        store.actor = a.find_user("manager")
        store.log_change("Deleted", Crop, 2, "Onion", "Onion")
        self.assertEqual([r[3] for r in db.audit], ["Edited", "Deleted"])
        when, user, role = db.audit[1][:3]
        self.assertIsInstance(when, datetime); self.assertEqual((user, role), ("manager", "Farm Manager"))
        self.assertEqual([h["actor_username"] for h in heard], ["admin", "manager"])   # instant listeners
        self.assertTrue(db.audit[0][8] and not db.audit[1][8])      # admin's own action pre-read

    def test_in_place_edit_and_user_changes_are_described(self):
        db, store, a = make()
        store.actor = a.find_user("admin")
        repo = store.repo(User)
        worker = a.find_user("worker")
        repo._snap[worker.id] = worker.to_row()
        worker.full_name = "Aminata S. Sesay"; worker.set_password("newpass99")
        repo.update(worker)
        det = db.audit[-1][7]
        self.assertIn("Full name: Aminata Sesay → Aminata S. Sesay", det)
        self.assertNotIn("pbkdf2", det)                                  # hashes never reach the log
        a.reset_password(worker, "another99", store.actor)
        self.assertEqual(db.audit[-1][3], "Password changed")

    def test_failed_login_logged_for_real_accounts_only(self):
        db, store, a = make()
        with self.assertRaises(ValueError): a.authenticate("manager", "nope", "Manager")
        with self.assertRaises(ValueError): a.authenticate("ghost", "nope", "Manager")
        self.assertEqual([r[3] for r in db.audit], ["Login failed"])
        self.assertEqual(db.audit[0][1], "manager")

    def test_describe(self):
        from app.services.audit import describe, severity
        e = {"actor_username": "manager", "actor_role": "Farm Manager", "action": "Edited", "entity_type": "Inventory",
             "record_label": "Urea", "details": "Quantity: 10 → 4", "occurred_at": datetime(2026, 11, 30, 21, 35, 12)}
        self.assertEqual(describe(e), ("manager (Farm Manager) edited Inventory: Urea", "Quantity: 10 → 4", "2026-11-30 21:35:12"))
        self.assertEqual(severity(e), "info"); self.assertEqual(severity({**e, "action": "Deleted"}), "important")


if __name__ == "__main__":
    unittest.main()
