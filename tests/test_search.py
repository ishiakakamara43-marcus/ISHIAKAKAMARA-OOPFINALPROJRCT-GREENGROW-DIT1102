"""Search must find records by what the table SHOWS (names, crops, workers ...), with every typed word matching."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.data.repository import Store  # noqa: E402
from app.models import Crop, Farmer, Greenhouse, Harvest, Task, Worker  # noqa: E402
from test_store_sync import FakeDB  # noqa: E402


def _row(i, obj):
    return dict(zip([s.name for s in type(obj).FIELDS], obj.to_row()), id=i)


class SearchTests(unittest.TestCase):
    def setUp(self):
        db = FakeDB()
        db.tables["workers"] = [
            _row(1, Worker(full_name="Aminata Kamara", email="aminata@farm.com", phone="076111222",
                           job_title="Irrigation Technician", daily_wage=50, status="Active")),
            _row(2, Worker(full_name="Musa Bangura", email="musa@farm.com", phone="076333444",
                           job_title="Picker", daily_wage=40, status="On leave")),
        ]
        db.tables["farmers"] = [
            _row(1, Farmer(full_name="Ibrahim Sesay", email="ibrahim@farm.com", phone="077555666",
                           farm_name="Green Valley Farm", location="Kambia")),
        ]
        db.tables["crops"] = [
            _row(1, Crop(name="Tomatoes", variety="Roma", location="GH-01", planted_on=date(2026, 1, 1),
                         expected_harvest=date(2026, 5, 1), stage="Growing", health="Healthy", expected_yield_kg=500)),
            _row(2, Crop(name="Onions", variety="Red", location="East Terrace", planted_on=date(2026, 1, 1),
                         expected_harvest=date(2026, 5, 1), stage="Growing", health="Healthy", expected_yield_kg=300)),
        ]
        db.tables["tasks"] = [
            _row(1, Task(title="Water the rows", category="Irrigation", location="GH-01", due_date=date(2026, 3, 1),
                         status="Pending", worker_id=1)),
        ]
        db.tables["harvests"] = [
            _row(1, Harvest(crop_id=1, harvested_on=date(2026, 4, 1), quantity_kg=120, price_per_kg=2, grade="A")),
        ]
        self.store = Store(db)
        self.store.load_all()

    def names(self, cls, text):
        return [r.summary() for r in self.store.repo(cls).search(text)]

    def test_blank_returns_everything(self):
        self.assertEqual(len(self.names(Worker, "")), 2)
        self.assertEqual(len(self.names(Worker, "   ")), 2)

    def test_worker_farmer_and_farm_keywords(self):
        self.assertEqual(len(self.names(Worker, "aminata")), 1)
        self.assertEqual(len(self.names(Worker, "TECHNICIAN")), 1)            # job title, any case
        self.assertEqual(len(self.names(Worker, "on leave")), 1)               # status
        self.assertEqual(len(self.names(Farmer, "green valley")), 1)           # farm name
        self.assertEqual(len(self.names(Farmer, "kambia")), 1)                 # location
        self.assertEqual(self.names(Worker, "nobody here"), [])

    def test_words_may_come_in_any_order(self):
        self.assertEqual(len(self.names(Worker, "kamara aminata")), 1)
        self.assertEqual(len(self.names(Worker, "aminata picker")), 0)         # every word must match the same record

    def test_linked_names_are_searchable(self):
        self.assertEqual([t.title for t in self.store.repo(Task).search("aminata")], ["Water the rows"])   # assigned worker
        self.assertEqual(len(self.store.repo(Harvest).search("tomatoes")), 1)                              # harvested crop
        self.assertEqual(self.store.repo(Harvest).search("onions"), [])

    def test_crop_search_by_name_variety_location(self):
        self.assertEqual(len(self.names(Crop, "tomato")), 1)
        self.assertEqual(len(self.names(Crop, "roma")), 1)
        self.assertEqual(len(self.names(Crop, "east terrace")), 1)

    def test_empty_tables_do_not_error(self):
        self.assertEqual(self.store.repo(Greenhouse).search("anything"), [])


if __name__ == "__main__":
    unittest.main()
