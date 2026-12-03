"""Store.sync(): the in-memory cache (which every chart is drawn from) must follow the database."""
import hashlib
import re
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.repository import Store  # noqa: E402
from app.models import Crop, Harvest  # noqa: E402


class FakeDB:
    """Minimal stand-in for Database: tables are lists of row dicts."""

    def __init__(self):
        self.tables: dict[str, list[dict]] = {}
        self.next_id = 1

    def execute(self, sql, params=None):
        sql = " ".join(sql.split())
        m = re.search(r"FROM (\w+)", sql)
        table = m.group(1) if m else ""
        rows = self.tables.setdefault(table, [])
        if sql.startswith("SELECT md5"):
            blob = "|".join(str(sorted(r.items())) for r in sorted(rows, key=lambda r: r["id"]))
            return [{"sig": hashlib.md5(blob.encode()).hexdigest()}]
        if sql.startswith("SELECT * FROM"):
            return [dict(r) for r in rows]
        if sql.startswith("SELECT setting_key"):
            return []
        raise AssertionError(sql)

    # helpers acting like "someone else changed the database"
    def insert(self, table, **row):
        row["id"] = self.next_id
        self.next_id += 1
        self.tables.setdefault(table, []).append(row)
        return row["id"]


def crop_row(i, name="Tomatoes", kg=100.0):
    return dict(id=i, name=name, variety="", location="GH-01", planted_on=date(2026, 1, 1),
                expected_harvest=date(2026, 6, 1), stage="Growing", health="Healthy", expected_yield_kg=kg)


class StoreSyncTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDB()
        self.store = Store(self.db)
        self.store.load_all()

    def test_no_change_reports_nothing(self):
        self.assertEqual(self.store.sync(), set())

    def test_external_add_edit_delete_are_picked_up(self):
        self.db.tables["crops"] = [crop_row(1)]
        self.assertEqual(self.store.sync(), {"crops"})
        self.assertEqual(len(self.store.repo(Crop).all()), 1)
        self.assertEqual(self.store.sync(), set())            # now in step again

        self.db.tables["crops"][0]["expected_yield_kg"] = 999.0   # edit
        self.assertEqual(self.store.sync(), {"crops"})
        self.assertEqual(self.store.repo(Crop).get(1).expected_yield_kg, 999.0)

        self.db.tables["crops"] = []                              # delete
        self.assertEqual(self.store.sync(), {"crops"})
        self.assertEqual(self.store.repo(Crop).all(), [])

    def test_cascade_delete_reloads_child_table(self):
        self.db.tables["crops"] = [crop_row(1)]
        self.db.tables["harvests"] = [dict(id=1, crop_id=1, harvested_on=date(2026, 5, 1),
                                           quantity_kg=50.0, price_per_kg=2.0, grade="A")]
        self.store.sync()
        self.assertEqual(len(self.store.repo(Harvest).all()), 1)
        # ON DELETE CASCADE removes the harvest together with its crop
        self.db.tables["crops"] = []
        self.db.tables["harvests"] = []
        self.assertEqual(self.store.sync(), {"crops", "harvests"})
        self.assertEqual(self.store.repo(Harvest).all(), [])


if __name__ == "__main__":
    unittest.main()
