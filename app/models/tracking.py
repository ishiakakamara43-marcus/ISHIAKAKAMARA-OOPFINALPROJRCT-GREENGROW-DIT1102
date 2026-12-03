"""Daily work tracking for Workers and Farmers: attendance and activity / performance records.

Both record types belong to exactly ONE person: either a worker (``worker_id``) or a farmer (``farmer_id``).
"""
from __future__ import annotations

import re
from datetime import date

from .base import Entity, FieldSpec
from .farm import TASK_CATEGORIES

_TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")

RATINGS = ("Not rated", "Poor", "Needs improvement", "Satisfactory", "Good", "Excellent")   # score = index (0 = unrated)


def rating_score(label: str | None) -> int:
    return RATINGS.index(label) if label in RATINGS else 0


def parse_time(text: str | None) -> int | None:
    """'08:30' -> minutes since midnight (None when blank). Raises ValueError for anything else."""
    text = (text or "").strip()
    if not text:
        return None
    m = _TIME.fullmatch(text)
    if not m:
        raise ValueError("Time must look like HH:MM, for example 08:30.")
    return int(m.group(1)) * 60 + int(m.group(2))


class PersonRecord(Entity):
    """Shared behaviour: a record that belongs to one worker OR one farmer."""

    @property
    def person_kind(self) -> str:
        return "worker" if self.worker_id is not None else "farmer"

    @property
    def person_id(self) -> int | None:
        return self.worker_id if self.worker_id is not None else self.farmer_id

    def _check_person(self) -> None:
        if (self.worker_id is None) == (self.farmer_id is None):
            raise ValueError("Choose exactly one person: a worker or a farmer.")


class AttendanceRecord(PersonRecord):
    TABLE = "attendance_records"
    TITLE = "Attendance"
    STATUSES = ("Present", "Late", "Half day", "Absent", "On leave")
    FIELDS = (
        FieldSpec("worker_id", "Worker", "ref", required=False, ref="workers"),
        FieldSpec("farmer_id", "Farmer", "ref", required=False, ref="farmers"),
        FieldSpec("work_date", "Date", "date"),
        FieldSpec("status", "Status", "choice", choices=STATUSES, default="Present"),
        FieldSpec("check_in", "Check-in (HH:MM)", required=False),
        FieldSpec("check_out", "Check-out (HH:MM)", required=False),
        FieldSpec("hours_worked", "Hours worked", "float", default=0.0, minimum=0),
        FieldSpec("notes", "Notes", required=False),
    )

    def validate(self) -> None:
        self._check_person()
        start, end = parse_time(self.check_in), parse_time(self.check_out)
        if start is not None and end is not None:
            if end <= start:
                raise ValueError("Check-out must be later than check-in.")
            if not self.hours_worked:                       # work out the hours when they were left at 0
                self.hours_worked = round((end - start) / 60, 2)
        if (self.hours_worked or 0) > 24:
            raise ValueError("Hours worked cannot be more than 24 in one day.")
        if self.status in ("Absent", "On leave"):
            self.hours_worked = 0.0

    def validate_against(self, store) -> None:
        """One attendance record per person per day."""
        for other in store.repo(AttendanceRecord).all():
            if (other.id != self.id and other.work_date == self.work_date
                    and other.worker_id == self.worker_id and other.farmer_id == self.farmer_id):
                raise ValueError(f"Attendance for {self.work_date:%d %b %Y} is already recorded for this person. "
                                 "Edit the existing record instead.")

    def summary(self) -> str:
        return f"{self.person_kind.title()} #{self.person_id} attendance {self.work_date:%d %b %Y}: {self.status}"


class ActivityLog(PersonRecord):
    """One piece of work done on one day: what, where, how long, how much, how well."""

    TABLE = "activity_logs"
    TITLE = "Activities"
    CATEGORIES = TASK_CATEGORIES + ("Farm visit", "Training", "Record keeping")
    FIELDS = (
        FieldSpec("worker_id", "Worker", "ref", required=False, ref="workers"),
        FieldSpec("farmer_id", "Farmer", "ref", required=False, ref="farmers"),
        FieldSpec("log_date", "Date", "date"),
        FieldSpec("activity", "Activity"),
        FieldSpec("category", "Category", "choice", choices=CATEGORIES, default="Other"),
        FieldSpec("location", "Location", required=False),
        FieldSpec("task_id", "Linked task", "ref", required=False, ref="tasks"),
        FieldSpec("hours_spent", "Hours spent", "float", default=0.0, minimum=0),
        FieldSpec("target_units", "Target (units)", "float", default=0.0, minimum=0),
        FieldSpec("units_completed", "Completed (units)", "float", default=0.0, minimum=0),
        FieldSpec("unit", "Unit (e.g. kg, beds, rows)", required=False, default="units"),
        FieldSpec("progress_pct", "Progress (%)", "int", default=0, minimum=0),
        FieldSpec("rating", "Performance rating", "choice", choices=RATINGS, default="Not rated"),
        FieldSpec("work_completed", "Work completed", required=False),
        FieldSpec("remarks", "Remarks", required=False),
    )

    def validate(self) -> None:
        self._check_person()
        if (self.hours_spent or 0) > 24:
            raise ValueError("Hours spent cannot be more than 24 in one day.")
        if (self.progress_pct or 0) > 100:
            raise ValueError("Progress cannot be more than 100%.")

    def productivity_pct(self) -> float | None:
        """Share of the target achieved; falls back to the progress figure when no target was set."""
        if (self.target_units or 0) > 0:
            return round((self.units_completed or 0) / self.target_units * 100, 1)
        if (self.progress_pct or 0) > 0 or (self.units_completed or 0) > 0:
            return float(self.progress_pct or 0)
        return None

    @property
    def score(self) -> int:
        return rating_score(self.rating)

    def summary(self) -> str:
        return f"{self.person_kind.title()} #{self.person_id}: {self.activity} ({self.log_date:%d %b %Y})"


__all__ = ["AttendanceRecord", "ActivityLog", "PersonRecord", "RATINGS", "rating_score", "parse_time", "date"]
