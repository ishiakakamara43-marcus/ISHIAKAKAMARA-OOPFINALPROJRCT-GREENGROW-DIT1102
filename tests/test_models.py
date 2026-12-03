import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.repository import Store
from app.models import (
    ALL_ENTITIES,
    CalendarEvent,
    Crop,
    Entity,
    Expense,
    Farmer,
    Harvest,
    InventoryItem,
    Person,
    User,
    Worker,
)
from app.services.auth import AuthService
from app.services.reports import ReportBuilder
from app.services.settings import SettingsService


class _FakeDB:
    """In-memory mock DB for testing Repository / Store / AuthService without PostgreSQL."""

    def __init__(self):
        self._seq = 1
        self._settings = {}

    def execute(self, sql: str, params=None):
        s = sql.strip().upper()
        if s.startswith("INSERT INTO APP_SETTINGS"):
            self._settings[params[0]] = params[1]
            return []
        if s.startswith("SELECT SETTING_KEY"):
            return [{"setting_key": k, "setting_value": v} for k, v in self._settings.items()]
        if "RETURNING ID" in s:
            nid = self._seq
            self._seq += 1
            return [{"id": nid}]
        return []


class ModelTests(unittest.TestCase):
    def test_abstract_person_cannot_be_created(self):
        with self.assertRaises(TypeError):
            Person(full_name="X")

    def test_polymorphic_summary(self):
        f = Farmer(full_name="Ama", farm_name="Sunrise", location="Bo")
        w = Worker(full_name="Kai", job_title="Picker")
        u = User(username="ama", full_name="Ama", user_role="Admin", password_hash=User.hash_password("secret"))
        self.assertIn("Sunrise", f.summary())
        self.assertIn("Picker", w.summary())
        self.assertIn("@ama", u.summary())
        self.assertEqual(u.role, "Admin")

    def test_validation(self):
        with self.assertRaises(ValueError):
            Worker(full_name="Kai", job_title="Picker", daily_wage=-5)
        with self.assertRaises(ValueError):
            Worker(full_name="Kai", job_title="Picker", phone="abc")

    def test_crop_progress_and_rule(self):
        c = Crop(name="Tomato", location="GH-01", planted_on=date(2026, 1, 1), expected_harvest=date(2026, 4, 11))
        self.assertEqual(c.progress_percent(date(2026, 2, 20)), 50)
        self.assertEqual(c.days_to_harvest(date(2026, 4, 1)), 10)
        c.expected_harvest = date(2025, 1, 1)
        with self.assertRaises(ValueError):
            c.validate()

    def test_report_totals(self):
        crop = Crop(id=1, name="Tomato", location="GH-01", planted_on=date(2026, 1, 1), expected_harvest=date(2026, 5, 1))
        h = Harvest(crop_id=1, harvested_on=date(2026, 5, 2), quantity_kg=100, price_per_kg=2)
        e = Expense(description="Seeds", category="Seeds", amount=50, spent_on=date(2026, 1, 2))
        r = ReportBuilder([crop], [h], [e], [])
        self.assertEqual(r.net_profit(), 150.0)
        self.assertEqual(r.profit_margin(), 75.0)
        self.assertEqual(r.yield_by_crop(), {"Tomato": 100.0})

    def test_user_password_hashing_and_roles(self):
        hashed = User.hash_password("FarmPass99")
        self.assertTrue(hashed.startswith("pbkdf2_sha256$"))
        self.assertNotIn("FarmPass99", hashed)
        self.assertTrue(User.verify_password("FarmPass99", hashed))
        self.assertFalse(User.verify_password("wrong", hashed))

        admin = User(username="boss", full_name="Boss", user_role="Admin", password_hash=hashed)
        viewer = User(username="guest", full_name="Guest", user_role="Viewer", password_hash=hashed)
        self.assertTrue(admin.can("manage_users"))
        self.assertTrue(admin.can("delete"))
        self.assertFalse(viewer.can("create"))
        self.assertFalse(viewer.can("delete"))
        self.assertTrue(viewer.can("view"))
        self.assertNotIn("Password hash", User.columns())

    def test_auth_service_login_and_password_change(self):
        store = Store(_FakeDB())
        auth = AuthService(store)
        added = auth.ensure_default_users()
        self.assertGreaterEqual(added, 4)

        user = auth.authenticate("admin", "admin123")
        self.assertEqual(user.user_role, "Admin")
        self.assertIsNotNone(user.last_login)

        with self.assertRaises(ValueError):
            auth.authenticate("admin", "bad_password")

        auth.change_password(user, "admin123", "newpass123", "newpass123")
        self.assertEqual(auth.authenticate("admin", "newpass123").username, "admin")

    def test_inventory_item_and_calendar_event(self):
        item = InventoryItem(
            name="NPK Fertilizer",
            category="Fertilizers",
            unit="Kg",
            quantity=8,
            reorder_level=10,
            unit_cost=4.5,
            status="Low Stock",
        )
        self.assertEqual(item.total_value, 36.0)
        self.assertTrue(item.is_low_stock())
        self.assertIn("NPK Fertilizer", item.summary())

        past_ev = CalendarEvent(
            title="Field Check",
            category="Inspection",
            event_date=date.today() - timedelta(days=2),
            priority="High",
            status="Upcoming",
        )
        self.assertTrue(past_ev.is_overdue())

    def test_settings_service(self):
        store = Store(_FakeDB())
        svc = SettingsService(store)
        svc.set("currency", "EUR (€)")
        self.assertEqual(svc.currency_symbol(), "€")
        self.assertEqual(svc.format_money(1250), "€1,250")


if __name__ == "__main__":
    unittest.main()
