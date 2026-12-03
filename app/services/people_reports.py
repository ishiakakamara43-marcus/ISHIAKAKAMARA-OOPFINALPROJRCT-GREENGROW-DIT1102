"""Daily performance, attendance and productivity figures for Workers and Farmers (no GUI, no database).

Everything here works on plain lists of model objects, so it is easy to unit-test.

How the numbers are worked out
* Attendance %   = (Present + Late + 0.5 x Half day) / (days recorded, not counting "On leave")
* Productivity % = units completed / target units (or the progress figure when no target was set); averaged per day
* Rating         = average of the performance ratings given (Poor = 1 ... Excellent = 5; "Not rated" is ignored)
* Task progress  = 100% when the task is Done, otherwise the latest progress recorded in the person's activity logs
* Overall score  = average of the available parts: attendance %, productivity % (max 100), rating / 5, task completion %
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from ..models.tracking import RATINGS
from .docexport import ExportDoc, Section, make_meta

ATTENDED = {"Present": 1.0, "Late": 1.0, "Half day": 0.5}


def _mean(values) -> float | None:
    values = [v for v in values if v is not None]
    return round(sum(values) / len(values), 1) if values else None


def _in_range(d: date, start: date | None, end: date | None) -> bool:
    return (start is None or d >= start) and (end is None or d <= end)


def fmt_pct(v) -> str:
    return "—" if v is None else f"{v:.0f}%"


def fmt_num(v, digits: int = 1) -> str:
    return "—" if v is None else f"{v:,.{digits}f}"


def rating_label(avg: float | None) -> str:
    if avg is None:
        return "—"
    return f"{avg:.1f} / 5 ({RATINGS[max(1, min(5, round(avg)))]})"


@dataclass
class DayRow:
    day: date
    attendance: str = ""
    check_in: str = ""
    check_out: str = ""
    hours: float = 0.0
    activities: list[str] = field(default_factory=list)
    completed: str = ""
    units_done: float = 0.0
    units_target: float = 0.0
    productivity: float | None = None
    rating: float | None = None
    remarks: list[str] = field(default_factory=list)


@dataclass
class PersonSummary:
    days_recorded: int = 0
    present: int = 0
    late: int = 0
    half_day: int = 0
    absent: int = 0
    on_leave: int = 0
    attendance_pct: float | None = None
    hours: float = 0.0
    activities: int = 0
    units_done: float = 0.0
    units_target: float = 0.0
    productivity: float | None = None
    rating: float | None = None
    tasks_assigned: int = 0
    tasks_done: int = 0
    tasks_open: int = 0
    tasks_overdue: int = 0
    task_completion: float | None = None
    score: float | None = None


def _mine(records, kind: str, pid: int):
    attr = "worker_id" if kind == "worker" else "farmer_id"
    return [r for r in records if getattr(r, attr) == pid]


def daily_rows(kind: str, pid: int, attendance, logs, start: date | None = None, end: date | None = None) -> list[DayRow]:
    """One row per day that has an attendance or activity record, oldest first."""
    days: dict[date, DayRow] = {}
    for a in _mine(attendance, kind, pid):
        if _in_range(a.work_date, start, end):
            row = days.setdefault(a.work_date, DayRow(a.work_date))
            row.attendance = a.status
            row.check_in, row.check_out = a.check_in or "", a.check_out or ""
            row.hours = float(a.hours_worked or 0)
            if a.notes:
                row.remarks.append(a.notes)
    prods: dict[date, list[float]] = {}
    rates: dict[date, list[int]] = {}
    for g in _mine(logs, kind, pid):
        if not _in_range(g.log_date, start, end):
            continue
        row = days.setdefault(g.log_date, DayRow(g.log_date))
        row.activities.append(g.activity)
        if g.work_completed:
            row.completed = (row.completed + "; " if row.completed else "") + g.work_completed
        row.units_done += float(g.units_completed or 0)
        row.units_target += float(g.target_units or 0)
        if not row.attendance and g.hours_spent:         # no attendance entry: use the hours logged on activities
            row.hours += float(g.hours_spent)
        p = g.productivity_pct()
        if p is not None:
            prods.setdefault(g.log_date, []).append(p)
        if g.score:
            rates.setdefault(g.log_date, []).append(g.score)
        if g.remarks:
            row.remarks.append(g.remarks)
    for d, row in days.items():
        if row.units_target > 0:
            row.productivity = round(row.units_done / row.units_target * 100, 1)
        else:
            row.productivity = _mean(prods.get(d, []))
        row.rating = _mean(rates.get(d, []))
    return [days[d] for d in sorted(days)]


def task_rows(kind: str, pid: int, tasks, logs, start=None, end=None, today: date | None = None):
    """(task, progress %, overdue?) for a worker's tasks: still open, or due inside the period."""
    if kind != "worker":
        return []
    today = today or date.today()
    latest: dict[int, tuple[date, int]] = {}
    for g in _mine(logs, "worker", pid):
        if g.task_id is not None and (end is None or g.log_date <= end):
            if g.task_id not in latest or g.log_date >= latest[g.task_id][0]:
                latest[g.task_id] = (g.log_date, g.progress_pct or 0)
    out = []
    for t in sorted((t for t in tasks if t.worker_id == pid), key=lambda t: t.due_date):
        if t.status == "Done" and not _in_range(t.due_date, start, end):
            continue
        progress = 100 if t.status == "Done" else latest.get(t.id, (None, 0))[1]
        out.append((t, progress, t.status != "Done" and t.due_date < today))
    return out


def summarize(kind: str, pid: int, attendance, logs, tasks, start=None, end=None, today: date | None = None) -> PersonSummary:
    s = PersonSummary()
    att = [a for a in _mine(attendance, kind, pid) if _in_range(a.work_date, start, end)]
    for a in att:
        s.present += a.status == "Present"
        s.late += a.status == "Late"
        s.half_day += a.status == "Half day"
        s.absent += a.status == "Absent"
        s.on_leave += a.status == "On leave"
    s.days_recorded = len(att)
    counted = len(att) - s.on_leave
    if counted > 0:
        s.attendance_pct = round((s.present + s.late + 0.5 * s.half_day) / counted * 100, 1)
    days = daily_rows(kind, pid, attendance, logs, start, end)
    s.hours = round(sum(d.hours for d in days), 2)
    mine_logs = [g for g in _mine(logs, kind, pid) if _in_range(g.log_date, start, end)]
    s.activities = len(mine_logs)
    s.units_done = round(sum(float(g.units_completed or 0) for g in mine_logs), 2)
    s.units_target = round(sum(float(g.target_units or 0) for g in mine_logs), 2)
    s.productivity = _mean(d.productivity for d in days)
    s.rating = _mean(g.score for g in mine_logs if g.score)
    trows = task_rows(kind, pid, tasks, logs, start, end, today)
    s.tasks_assigned = len(trows)
    s.tasks_done = sum(1 for t, _, _ in trows if t.status == "Done")
    s.tasks_open = s.tasks_assigned - s.tasks_done
    s.tasks_overdue = sum(1 for _, _, late in trows if late)
    if s.tasks_assigned:
        s.task_completion = round(s.tasks_done / s.tasks_assigned * 100, 1)
    parts = [s.attendance_pct,
             None if s.productivity is None else min(100.0, s.productivity),
             None if s.rating is None else s.rating / 5 * 100,
             s.task_completion]
    s.score = _mean(parts)
    return s


def person_name(p) -> str:
    return p.full_name


def person_role(kind: str, p) -> str:
    return p.job_title if kind == "worker" else p.farm_name


# ----------------------------------------------------------------------------- report documents
def _period_text(start, end) -> str:
    if start and end:
        return f"{start:%d %b %Y} to {end:%d %b %Y}"
    return "All recorded dates"


def _summary_facts(s: PersonSummary) -> list[list[str]]:
    return [
        ["Days recorded", str(s.days_recorded)],
        ["Present / Late / Half day", f"{s.present} / {s.late} / {s.half_day}"],
        ["Absent / On leave", f"{s.absent} / {s.on_leave}"],
        ["Attendance rate", fmt_pct(s.attendance_pct)],
        ["Total hours worked", fmt_num(s.hours, 1)],
        ["Activities recorded", str(s.activities)],
        ["Units completed / target", f"{s.units_done:,.1f} / {s.units_target:,.1f}"],
        ["Average productivity", fmt_pct(s.productivity)],
        ["Average performance rating", rating_label(s.rating)],
        ["Tasks assigned / done / open / overdue",
         f"{s.tasks_assigned} / {s.tasks_done} / {s.tasks_open} / {s.tasks_overdue}"],
        ["Task completion", fmt_pct(s.task_completion)],
        ["Overall performance score", fmt_pct(s.score)],
    ]


DAILY_HEADERS = ["Date", "Attendance", "Check-in", "Check-out", "Hours", "Activities", "Work completed",
                 "Units done", "Target", "Productivity", "Rating", "Remarks"]


def daily_table(rows: list[DayRow]) -> list[list[str]]:
    return [[f"{r.day:%Y-%m-%d}", r.attendance or "—", r.check_in or "—", r.check_out or "—",
             fmt_num(r.hours, 1), "; ".join(r.activities) or "—", r.completed or "—",
             f"{r.units_done:g}", f"{r.units_target:g}", fmt_pct(r.productivity),
             "—" if r.rating is None else f"{r.rating:.1f}", "; ".join(r.remarks) or "—"] for r in rows]


def build_individual_doc(kind: str, person, store_label, attendance, logs, tasks, start=None, end=None,
                         user=None, farm: str = "", today: date | None = None) -> ExportDoc:
    """Detailed report for one worker or farmer. `store_label(table, id)` names linked records."""
    summary = summarize(kind, person.id, attendance, logs, tasks, start, end, today)
    days = daily_rows(kind, person.id, attendance, logs, start, end)
    title = f"{kind.title()} Performance Report - {person.full_name}"
    meta = make_meta(user, None, "", farm)
    meta += [("Person", f"{person.full_name} ({person_role(kind, person)})"), ("Period", _period_text(start, end))]
    doc = ExportDoc(title=title, subtitle=f"{person_role(kind, person)} · {_period_text(start, end)}", meta=meta, landscape=True)
    doc.sections.append(Section("Summary", "facts", rows=_summary_facts(summary)))
    doc.sections.append(Section("Daily performance", "table", headers=DAILY_HEADERS, rows=daily_table(days)))
    mine_att = sorted((a for a in _mine(attendance, kind, person.id) if _in_range(a.work_date, start, end)),
                      key=lambda a: a.work_date)
    doc.sections.append(Section("Attendance record", "table",
                                headers=["Date", "Status", "Check-in", "Check-out", "Hours", "Notes"],
                                rows=[[f"{a.work_date:%Y-%m-%d}", a.status, a.check_in or "—", a.check_out or "—",
                                       fmt_num(float(a.hours_worked or 0), 1), a.notes or "—"] for a in mine_att]))
    mine_logs = sorted((g for g in _mine(logs, kind, person.id) if _in_range(g.log_date, start, end)),
                       key=lambda g: g.log_date)
    doc.sections.append(Section("Activity and performance log", "table",
                                headers=["Date", "Activity", "Category", "Location", "Task", "Hours", "Done / Target",
                                         "Progress", "Rating", "Work completed", "Remarks"],
                                rows=[[f"{g.log_date:%Y-%m-%d}", g.activity, g.category, g.location or "—",
                                       store_label("tasks", g.task_id) or "—", fmt_num(float(g.hours_spent or 0), 1),
                                       f"{g.units_completed:g} / {g.target_units:g} {g.unit or ''}".strip(),
                                       f"{g.progress_pct or 0}%", g.rating, g.work_completed or "—",
                                       g.remarks or "—"] for g in mine_logs]))
    if kind == "worker":
        trows = task_rows(kind, person.id, tasks, logs, start, end, today)
        doc.sections.append(Section("Assigned tasks and progress", "table",
                                    headers=["Task", "Category", "Location", "Due date", "Status", "Progress"],
                                    rows=[[t.title, t.category, t.location, f"{t.due_date:%Y-%m-%d}",
                                           "Overdue" if late else t.status, f"{pct}%"] for t, pct, late in trows]))
    notes = Section("Notes", "text", paragraphs=[
        "Attendance rate = (Present + Late + half of Half days) / days recorded, not counting leave.",
        "Productivity = units completed / target units. Overall score = average of attendance, productivity, "
        "rating and task completion where available."])
    doc.sections.append(notes)
    doc.sections = [s for s in doc.sections if s.kind in ("facts", "text") or s.rows]
    return doc


TEAM_HEADERS = ["Name", "Role / Farm", "Days", "Present", "Late", "Absent", "Leave", "Attendance", "Hours",
                "Activities", "Units done", "Productivity", "Rating", "Tasks done / assigned", "Overdue", "Score"]


def team_rows(kind: str, people, attendance, logs, tasks, start=None, end=None, today=None):
    """[(person, PersonSummary)] ranked by overall score (best first, unscored last)."""
    rows = [(p, summarize(kind, p.id, attendance, logs, tasks, start, end, today)) for p in people]
    rows.sort(key=lambda r: (r[1].score is None, -(r[1].score or 0), r[0].full_name.lower()))
    return rows


def team_table(kind: str, rows) -> list[list[str]]:
    return [[p.full_name, person_role(kind, p) or "—", str(s.days_recorded), str(s.present), str(s.late),
             str(s.absent), str(s.on_leave), fmt_pct(s.attendance_pct), fmt_num(s.hours, 1), str(s.activities),
             f"{s.units_done:,.1f}", fmt_pct(s.productivity),
             "—" if s.rating is None else f"{s.rating:.1f}",
             f"{s.tasks_done} / {s.tasks_assigned}", str(s.tasks_overdue), fmt_pct(s.score)] for p, s in rows]


def build_team_doc(kind: str, people, attendance, logs, tasks, start=None, end=None, user=None, farm: str = "",
                   today: date | None = None) -> ExportDoc:
    """Overall report for every worker or farmer, with team totals and a ranking."""
    noun = "Workers" if kind == "worker" else "Farmers"
    rows = team_rows(kind, people, attendance, logs, tasks, start, end, today)
    sums = [s for _, s in rows]
    meta = make_meta(user, len(rows), "", farm) + [("Period", _period_text(start, end))]
    doc = ExportDoc(title=f"{noun} Overall Performance Report", subtitle=f"{len(rows)} {noun.lower()} · {_period_text(start, end)}",
                    meta=meta, landscape=True)
    total_att = sum(s.days_recorded - s.on_leave for s in sums)
    weighted = sum(s.present + s.late + 0.5 * s.half_day for s in sums)
    facts = [
        [f"Total {noun.lower()}", str(len(rows))],
        ["Team attendance rate", fmt_pct(round(weighted / total_att * 100, 1) if total_att else None)],
        ["Total hours worked", fmt_num(sum(s.hours for s in sums), 1)],
        ["Activities recorded", str(sum(s.activities for s in sums))],
        ["Units completed / target", f"{sum(s.units_done for s in sums):,.1f} / {sum(s.units_target for s in sums):,.1f}"],
        ["Average productivity", fmt_pct(_mean(s.productivity for s in sums))],
        ["Average performance rating", rating_label(_mean(s.rating for s in sums))],
        ["Average overall score", fmt_pct(_mean(s.score for s in sums))],
    ]
    if kind == "worker":
        facts.append(["Tasks done / assigned / overdue",
                      f"{sum(s.tasks_done for s in sums)} / {sum(s.tasks_assigned for s in sums)} / {sum(s.tasks_overdue for s in sums)}"])
    doc.sections.append(Section("Team summary", "facts", rows=facts))
    doc.sections.append(Section(f"{noun} ranked by overall score", "table", headers=TEAM_HEADERS,
                                rows=team_table(kind, rows)))
    # day-by-day team activity so the totals can be traced back
    by_day: dict[date, list[DayRow]] = {}
    for p in people:
        for r in daily_rows(kind, p.id, attendance, logs, start, end):
            by_day.setdefault(r.day, []).append(r)
    day_rows = []
    for d in sorted(by_day):
        rs = by_day[d]
        attended = sum(ATTENDED.get(r.attendance, 0) for r in rs)
        counted = sum(1 for r in rs if r.attendance and r.attendance != "On leave")
        day_rows.append([f"{d:%Y-%m-%d}", str(counted), fmt_pct(round(attended / counted * 100, 1) if counted else None),
                         fmt_num(sum(r.hours for r in rs), 1), str(sum(len(r.activities) for r in rs)),
                         f"{sum(r.units_done for r in rs):,.1f}", fmt_pct(_mean(r.productivity for r in rs)),
                         "—" if _mean(r.rating for r in rs) is None else f"{_mean(r.rating for r in rs):.1f}"])
    doc.sections.append(Section("Daily team performance", "table",
                                headers=["Date", "People recorded", "Attendance", "Hours", "Activities", "Units done",
                                         "Productivity", "Avg rating"], rows=day_rows))
    doc.sections = [s for s in doc.sections if s.kind in ("facts", "text") or s.rows]
    return doc


def default_period(days: int = 30, today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
    return today - timedelta(days=days - 1), today
