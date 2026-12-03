import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models import User
from app.services.audit import ACTIONS, AuditService


class _FakeDB:
    """Just enough of audit_log for the service: INSERT / SELECT by id / UPDATE / DELETE."""

    def __init__(self):
        self.rows, self.next_id = [], 1

    def execute(self, sql, params=None):
        sql = " ".join(sql.split())
        if sql.startswith("INSERT INTO audit_log"):
            keys = ("occurred_at", "actor_username", "actor_role", "action", "entity_type", "record_id",
                    "record_label", "details", "is_read")
            row = dict(zip(keys, params), id=self.next_id)
            self.next_id += 1
            self.rows.append(row)
            return []
        if sql.startswith("SELECT * FROM audit_log WHERE id = %s"):
            return [dict(r) for r in self.rows if r["id"] == params[0]]
        if sql.startswith("UPDATE audit_log SET record_label"):
            for r in self.rows:
                if r["id"] == params[2]:
                    r["record_label"], r["details"] = params[0], params[1]
            return []
        if sql.startswith("DELETE FROM audit_log WHERE id = ANY"):
            self.rows = [r for r in self.rows if r["id"] not in params[0]]
            return []
        if sql.startswith("SELECT id FROM audit_log WHERE id = ANY"):
            return [{"id": r["id"]} for r in self.rows if r["id"] in params[0]]
        raise AssertionError(sql)


def _user(role):
    return User(username="u_" + role.split()[0].lower(), full_name="X", user_role=role, password_hash="x")


class ManageEntriesTests(unittest.TestCase):
    def setUp(self):
        self.db = _FakeDB()
        self.audit = AuditService(self.db)
        self.admin, self.worker = _user("Admin"), _user("Worker")
        self.audit.record(self.worker, "Added", "Crops", 1, "Tomatoes", "first")
        self.audit.record(self.worker, "Edited", "Crops", 1, "Tomatoes", "second")
        self.audit.record(self.worker, "Added", "Tasks", 2, "Water", "third")

    def test_new_actions_are_accepted(self):
        for a in ("Message sent", "Log edited", "Log deleted"):
            self.assertIn(a, ACTIONS)
        self.audit.record(self.admin, "Message sent", "Workers", None, "Email", "2 delivered, 0 failed (via Email)")
        self.assertEqual(self.db.rows[-1]["action"], "Message sent")

    def test_edit_changes_text_only_and_is_logged(self):
        self.assertTrue(self.audit.update_entry(self.admin, 1, "Cherry tomatoes", "fixed note"))
        r = self.db.rows[0]
        self.assertEqual((r["record_label"], r["details"]), ("Cherry tomatoes", "fixed note"))
        self.assertEqual((r["actor_username"], r["action"]), (self.worker.username, "Added"))   # who / what unchanged
        self.assertEqual(self.db.rows[-1]["action"], "Log edited")

    def test_delete_removes_and_logs(self):
        self.assertEqual(self.audit.delete_entries(self.admin, [1, 3]), 2)
        self.assertEqual([r["id"] for r in self.db.rows if r["action"] != "Log deleted"], [2])
        self.assertEqual(self.db.rows[-1]["action"], "Log deleted")
        self.assertIn("Removed 2 entries", self.db.rows[-1]["details"])
        self.assertEqual(self.audit.delete_entries(self.admin, [999]), 0)   # unknown id is harmless

    def test_non_admin_cannot_edit_or_delete(self):
        with self.assertRaises(PermissionError):
            self.audit.update_entry(self.worker, 1, "x", "y")
        with self.assertRaises(PermissionError):
            self.audit.delete_entries(self.worker, [1])
        self.assertEqual(len(self.db.rows), 3)


if __name__ == "__main__":
    unittest.main()


class DeletePermanentTests(unittest.TestCase):
    def test_deleted_entries_stay_deleted_in_a_new_session(self):
        db = _FakeDB()
        a = AuditService(db)
        admin = _user("Admin")
        a.record(admin, "Added", "Crops", 1, "Tomatoes", "x")
        a.record(admin, "Added", "Crops", 2, "Onions", "y")
        a.delete_entries(admin, [1])
        restarted = AuditService(db)                           # new session on the same database
        self.assertIsNone(restarted.get_entry(1))
        self.assertIsNotNone(restarted.get_entry(2))

    def test_failed_delete_is_reported_not_hidden(self):
        class Stuck(_FakeDB):
            def execute(self, sql, params=None):
                if " ".join(sql.split()).startswith("DELETE FROM audit_log"):
                    return []                                   # database silently kept the rows
                return super().execute(sql, params)
        db = Stuck()
        a = AuditService(db)
        admin = _user("Admin")
        a.record(admin, "Added", "Crops", 1, "Tomatoes", "x")
        with self.assertRaises(RuntimeError):
            a.delete_entries(admin, [1])
