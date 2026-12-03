"""Notification bell: alerts are read individually, then kept or deleted, per user, without errors."""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models import CalendarEvent, InventoryItem, Task  # noqa: E402
from app.services.alert_center import AlertCenter, collect_alerts  # noqa: E402


class StateDB:
    """Stands in for the alert_states table."""
    def __init__(self, fail=False):
        self.rows, self.fail = {}, fail

    def execute(self, sql, params=None):
        if self.fail:
            raise RuntimeError("database down")
        sql = " ".join(sql.split())
        if sql.startswith("CREATE"):
            return []
        if sql.startswith("SELECT"):
            return [dict(alert_key=k, state=s) for (u, k), s in self.rows.items() if u == params[0]]
        if sql.startswith("INSERT"):
            self.rows[(params[0], params[1])] = params[2]
        elif sql.startswith("DELETE"):
            self.rows.pop((params[0], params[1]), None)
        return []


class Repo:
    def __init__(self, items):
        self.items = items

    def all(self):
        return self.items


class StubStore:
    def __init__(self, db, settings=None):
        today = date.today()
        item = InventoryItem(id=1, name="Urea", category="Fertilizers", unit="kg", quantity=2, reorder_level=10,
                             unit_cost=1, status="Low Stock")
        task = Task(id=7, title="Water rows", category="Irrigation", location="GH-01", due_date=today - timedelta(days=2),
                    status="Pending", worker_id=None)
        ev = CalendarEvent(id=3, title="Inspection", category="Inspection", location="North", event_date=today - timedelta(days=1),
                           event_time="09:00 AM", priority="High", status="Upcoming", notes="")
        self.data = {InventoryItem: [item], Task: [task], CalendarEvent: [ev]}
        self.db = db
        self.settings = settings or {}

    def repo(self, cls):
        return Repo(self.data[cls])

    def get_setting(self, key, default=""):
        return self.settings.get(key, default)

    def label(self, table, item_id):
        return ""


class AlertCenterTests(unittest.TestCase):
    def test_alerts_keep_original_wording_and_details(self):
        found = {a.key: a for a in collect_alerts(StubStore(StateDB()))}
        self.assertEqual(found["stock:1"].text, "Low Stock: Urea (2 kg left)")
        self.assertTrue(found["task:7"].text.startswith("Task Due: Water rows ("))
        self.assertIn(("Timing", "2 days overdue"), found["task:7"].details)
        self.assertEqual(found["event:3"].module, "Calendar")

    def test_read_keep_delete_flow_and_badge(self):
        c = AlertCenter(StubStore(StateDB()), "ann")
        self.assertEqual(c.unread_count(), 3)
        c.mark_read("task:7")
        self.assertEqual(c.unread_count(), 2)
        c.keep("stock:1")
        self.assertTrue(c.is_kept("stock:1"))
        self.assertEqual(c.unread_count(), 1)
        c.delete("event:3")
        self.assertEqual({a.key for a in c.alerts()}, {"stock:1", "task:7"})
        c.unkeep("stock:1")
        self.assertFalse(c.is_kept("stock:1"))

    def test_delete_all_spares_kept(self):
        c = AlertCenter(StubStore(StateDB()), "ann")
        c.keep("task:7")
        self.assertEqual(c.delete_all_not_kept(), 2)
        self.assertEqual([a.key for a in c.alerts()], ["task:7"])

    def test_state_is_saved_per_user(self):
        db = StateDB()
        store = StubStore(db)
        AlertCenter(store, "ann").delete("task:7")
        self.assertIn("task:7", {a.key for a in AlertCenter(store, "bob").alerts()})
        self.assertNotIn("task:7", {a.key for a in AlertCenter(store, "ann").alerts()})   # survives a restart

    def test_old_dismissed_alerts_stay_deleted(self):
        c = AlertCenter(StubStore(StateDB(), {"dismissed_alerts": "stock:1|gone:9"}), "ann")
        self.assertNotIn("stock:1", {a.key for a in c.alerts()})

    def test_database_failure_never_raises(self):
        c = AlertCenter(StubStore(StateDB(fail=True)), "ann")
        c.keep("stock:1")
        c.delete("task:7")
        c.mark_read("event:3")
        self.assertEqual([a.key for a in c.alerts()], ["stock:1", "event:3"])

    def test_deleted_alert_never_comes_back_even_after_restart(self):
        db = StateDB()
        store = StubStore(db)
        c = AlertCenter(store, "ann")
        c.delete("stock:1")
        store.data[InventoryItem][0].quantity = 50            # resolved ...
        store.data[InventoryItem][0].status = "In Stock"
        c.alerts()
        store.data[InventoryItem][0].quantity = 1             # ... and low again
        store.data[InventoryItem][0].status = "Low Stock"
        self.assertNotIn("stock:1", {a.key for a in c.alerts()})
        self.assertNotIn("stock:1", {a.key for a in AlertCenter(store, "ann").alerts()})   # new session

    def test_missing_table_is_created_and_delete_still_saved(self):
        class LateTable(StateDB):
            made = False

            def execute(self, sql, params=None):
                if sql.strip().startswith("CREATE"):
                    self.made = True
                    return []
                if not self.made and "alert_states" in sql and not sql.strip().startswith("CREATE"):
                    self.made = None if self.made is False and sql.startswith("SELECT") else self.made
                    if self.made is False:
                        raise RuntimeError('relation "alert_states" does not exist')
                return super().execute(sql, params)

        db = LateTable()
        db.made = False
        store = StubStore(db)
        c = AlertCenter(store, "ann")          # reload() creates the table
        db.made = False                        # simulate the table vanishing before the write
        c.delete("task:7")
        self.assertEqual(db.rows.get(("ann", "task:7")), "deleted")


if __name__ == "__main__":
    unittest.main()
