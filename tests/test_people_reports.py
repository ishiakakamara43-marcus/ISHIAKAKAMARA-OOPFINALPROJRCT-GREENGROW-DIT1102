"""Worker / Farmer attendance, activity records, performance figures and PDF / Excel reports."""
import os
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from xml.dom import minidom

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.repository import Store  # noqa: E402
from app.models import ActivityLog, AttendanceRecord, Farmer, Task, Worker  # noqa: E402
from app.services import people_reports as pr  # noqa: E402
from app.services.docexport import write_xlsx  # noqa: E402

TODAY = date(2026, 12, 1)


def att(i, wid, day, status="Present", hours=8.0, **kw):
    return AttendanceRecord(id=i, worker_id=wid, work_date=day, status=status, hours_worked=hours, **kw)


def log(i, wid, day, done, target, rating="Good", **kw):
    return ActivityLog(id=i, worker_id=wid, log_date=day, activity="Irrigation round", category="Irrigation",
                       target_units=target, units_completed=done, hours_spent=7, rating=rating, **kw)


class ModelTests(unittest.TestCase):
    def test_exactly_one_person_is_required(self):
        with self.assertRaises(ValueError):
            AttendanceRecord(work_date=TODAY).validate()
        with self.assertRaises(ValueError):
            AttendanceRecord(worker_id=1, farmer_id=2, work_date=TODAY).validate()
        AttendanceRecord(farmer_id=2, work_date=TODAY).validate()

    def test_hours_are_worked_out_from_times(self):
        a = AttendanceRecord(worker_id=1, work_date=TODAY, check_in="07:00", check_out="15:30")
        a.validate()
        self.assertEqual(a.hours_worked, 8.5)
        with self.assertRaises(ValueError):
            AttendanceRecord(worker_id=1, work_date=TODAY, check_in="9am").validate()
        with self.assertRaises(ValueError):
            AttendanceRecord(worker_id=1, work_date=TODAY, check_in="10:00", check_out="09:00").validate()

    def test_absent_has_no_hours(self):
        a = AttendanceRecord(worker_id=1, work_date=TODAY, status="Absent", hours_worked=5)
        a.validate()
        self.assertEqual(a.hours_worked, 0.0)

    def test_productivity(self):
        self.assertEqual(log(1, 1, TODAY, 33, 30).productivity_pct(), 110.0)
        self.assertEqual(ActivityLog(worker_id=1, log_date=TODAY, activity="x", progress_pct=60).productivity_pct(), 60.0)
        self.assertIsNone(ActivityLog(worker_id=1, log_date=TODAY, activity="x").productivity_pct())
        with self.assertRaises(ValueError):
            ActivityLog(worker_id=1, log_date=TODAY, activity="x", progress_pct=120).validate()

    def test_worker_and_farmer_have_richer_details(self):
        w = Worker(full_name="A B", job_title="Tech", hire_date=date(2025, 1, 1), skills="Irrigation")
        self.assertEqual(w.employment_type, "Full-time")
        f = Farmer(full_name="C D", farm_name="F", location="L", farm_size_ha=4, main_crops="Tomatoes")
        self.assertEqual(f.farm_size_ha, 4.0)

    def test_one_attendance_record_per_person_per_day(self):
        class DB:
            def execute(self, sql, params=None):
                return []
        store = Store(DB())
        store.repo(AttendanceRecord)._items[1] = att(1, 7, TODAY)
        with self.assertRaises(ValueError):
            att(None, 7, TODAY).validate_against(store)
        att(None, 8, TODAY).validate_against(store)             # another person: fine
        att(1, 7, TODAY).validate_against(store)                # editing the same record: fine


class ReportTests(unittest.TestCase):
    def setUp(self):
        d = lambda n: date(2026, 11, n)  # noqa: E731
        self.att = [att(1, 1, d(1)), att(2, 1, d(2), "Late", 7.5), att(3, 1, d(3), "Absent", 0),
                    att(4, 1, d(4), "On leave", 0), att(5, 2, d(1))]
        self.logs = [log(1, 1, d(1), 30, 30, "Good"), log(2, 1, d(2), 15, 30, "Poor"),
                     log(3, 1, d(2), 0, 0, "Not rated", task_id=10, progress_pct=60)]
        self.tasks = [Task(id=10, title="Irrigate", category="Irrigation", location="GH-01", due_date=date(2026, 11, 2),
                           status="Pending", worker_id=1),
                      Task(id=11, title="Clean", category="Cleaning", location="GH-02", due_date=date(2026, 11, 20),
                           status="Done", worker_id=1)]

    def test_summary_numbers(self):
        s = pr.summarize("worker", 1, self.att, self.logs, self.tasks, today=TODAY)
        self.assertEqual((s.present, s.late, s.absent, s.on_leave), (1, 1, 1, 1))
        self.assertEqual(s.attendance_pct, 66.7)                    # 2 of 3 counted days (leave excluded)
        self.assertEqual(s.hours, 15.5)
        self.assertEqual(s.productivity, 75.0)                      # day1 100%, day2 50%
        self.assertEqual(s.rating, 2.5)                             # Good = 4, Poor = 1; "Not rated" ignored
        self.assertEqual((s.tasks_assigned, s.tasks_done, s.tasks_overdue), (2, 1, 1))

    def test_task_progress_comes_from_logs(self):
        rows = pr.task_rows("worker", 1, self.tasks, self.logs, today=TODAY)
        self.assertEqual([(t.id, pct) for t, pct, _ in rows], [(10, 60), (11, 100)])

    def test_date_range_filters(self):
        s = pr.summarize("worker", 1, self.att, self.logs, self.tasks, date(2026, 11, 1), date(2026, 11, 1), TODAY)
        self.assertEqual(s.days_recorded, 1)
        self.assertEqual(s.attendance_pct, 100.0)

    def test_daily_rows(self):
        rows = pr.daily_rows("worker", 1, self.att, self.logs)
        self.assertEqual([r.day.day for r in rows], [1, 2, 3, 4])
        self.assertEqual(rows[1].attendance, "Late")
        self.assertEqual(rows[1].productivity, 50.0)

    def test_documents_and_xlsx(self):
        people = [Worker(id=1, full_name="Aminata & Co", job_title="Tech"), Worker(id=2, full_name="Bob", job_title="Field")]
        team = pr.build_team_doc("worker", people, self.att, self.logs, self.tasks, today=TODAY)
        one = pr.build_individual_doc("worker", people[0], lambda t, i: "Irrigate" if i == 10 else "",
                                      self.att, self.logs, self.tasks, today=TODAY)
        self.assertEqual(team.sections[1].rows[0][0], "Bob")        # Bob (full attendance, no tasks) outranks Aminata
        self.assertTrue(any(s.heading == "Assigned tasks and progress" for s in one.sections))
        for doc in (team, one):
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "r.xlsx")
                write_xlsx(doc, path)
                with zipfile.ZipFile(path) as zf:
                    self.assertIsNone(zf.testzip())
                    for name in zf.namelist():
                        minidom.parseString(zf.read(name))
                    self.assertIn("Aminata &amp; Co", "".join(zf.read(n).decode() for n in zf.namelist() if "sheet" in n))


if __name__ == "__main__":
    unittest.main()
