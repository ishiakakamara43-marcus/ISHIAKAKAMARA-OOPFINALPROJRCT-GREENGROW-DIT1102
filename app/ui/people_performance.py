"""Worker / Farmer performance windows.

* ``PerformanceDialog``  - one person: daily performance, activity log, attendance and assigned tasks, for any
                           period, with add / edit / delete and an Excel or PDF report.
* ``TeamReportDialog``   - every worker (or every farmer): ranked overall performance, daily totals, export.

Everything is read from, and saved to, the PostgreSQL-backed store (attendance_records and activity_logs tables).
"""
from __future__ import annotations

from datetime import date, timedelta
from html import escape as _esc

from PyQt6.QtCore import QDate, Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..models import ActivityLog, AttendanceRecord, Farmer, Task, Worker
from ..services import people_reports as pr
from ..services.i18n import tr
from .dialogs import save_entity
from .export_dialog import export_document
from .icons import person_avatar
from .widgets import Panel, StatCard, StatusBadge

STATUS_COLORS = {"Present": "#169B46", "Late": "#B7791F", "Half day": "#B7791F", "Absent": "#C0392B",
                 "On leave": "#2B6CB0", "Overdue": "#C0392B", "Done": "#169B46"}


def kind_of(person) -> str:
    return "worker" if isinstance(person, Worker) else "farmer"


def _screen_height(widget: QWidget) -> int:
    try:
        return widget.screen().availableGeometry().height()
    except Exception:
        return 800


def _farm_name(settings) -> str:
    try:
        return (settings.get("farm_name") or "") if settings is not None else ""
    except Exception:
        return ""


def make_table(headers: list[str], stretch: tuple[int, ...] = (), min_height: int = 220) -> QTableWidget:
    table = QTableWidget()
    table.setColumnCount(len(headers))
    table.setHorizontalHeaderLabels([tr(h) for h in headers])
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    table.setMinimumHeight(min_height)
    head = table.horizontalHeader()
    for c in range(len(headers)):
        head.setSectionResizeMode(c, QHeaderView.ResizeMode.Stretch if c in stretch
                                  else QHeaderView.ResizeMode.ResizeToContents)
    return table


def fill_table(table: QTableWidget, rows: list[list[str]], ids: list | None = None, color_col: int | None = None) -> None:
    table.setRowCount(len(rows))
    for r, cells in enumerate(rows):
        for c, text in enumerate(cells):
            item = QTableWidgetItem(text if text not in ("", None) else "—")
            if c == color_col and text in STATUS_COLORS:
                item.setForeground(QColor(STATUS_COLORS[text]))
            table.setItem(r, c, item)
        if ids is not None and table.item(r, 0) is not None:
            table.item(r, 0).setData(Qt.ItemDataRole.UserRole, ids[r])
        table.setRowHeight(r, 34)


def progress_cell(pct: int) -> QWidget:
    wrap = QWidget()
    wrap.setStyleSheet("background: transparent;")
    lay = QHBoxLayout(wrap)
    lay.setContentsMargins(6, 4, 6, 4)
    lay.setSpacing(8)
    bar = QProgressBar()
    bar.setRange(0, 100)
    bar.setValue(max(0, min(100, int(pct))))
    bar.setTextVisible(False)
    lbl = QLabel(f"{int(pct)}%")
    lbl.setFixedWidth(40)
    lbl.setStyleSheet("background: transparent; color: #2E4234; font-size: 8.5pt;")
    lay.addWidget(bar, 1)
    lay.addWidget(lbl)
    return wrap


class PeriodBar(QWidget):
    """Choose the period a report covers: a preset or a custom from / to date."""

    changed = pyqtSignal()
    PRESETS = ("Last 7 days", "Last 30 days", "Last 90 days", "This month", "All time", "Custom range")
    ALL_TIME, CUSTOM = 4, 5

    def __init__(self, default_index: int = 1, parent=None):
        super().__init__(parent)
        self._busy = False
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(QLabel("<b>" + tr("Period") + "</b>"))
        self.combo = QComboBox()
        self.combo.addItems([tr(p) for p in self.PRESETS])
        row.addWidget(self.combo)
        self.start_edit, self.end_edit = QDateEdit(), QDateEdit()
        for edit in (self.start_edit, self.end_edit):
            edit.setCalendarPopup(True)
            edit.setDisplayFormat("yyyy-MM-dd")
            edit.dateChanged.connect(self._edited)
        row.addWidget(QLabel(tr("From")))
        row.addWidget(self.start_edit)
        row.addWidget(QLabel(tr("To")))
        row.addWidget(self.end_edit)
        row.addStretch()
        self.combo.currentIndexChanged.connect(self._preset)
        self.combo.setCurrentIndex(default_index)
        self._apply_preset(default_index)

    def _apply_preset(self, idx: int) -> None:
        today = date.today()
        starts = {0: today - timedelta(days=6), 1: today - timedelta(days=29), 2: today - timedelta(days=89),
                  3: today.replace(day=1)}
        self._busy = True
        if idx in starts:
            s = starts[idx]
            self.start_edit.setDate(QDate(s.year, s.month, s.day))
            self.end_edit.setDate(QDate(today.year, today.month, today.day))
        custom = idx == self.CUSTOM
        self.start_edit.setEnabled(custom)
        self.end_edit.setEnabled(custom)
        self._busy = False

    def _preset(self, idx: int) -> None:
        self._apply_preset(idx)
        self.changed.emit()

    def _edited(self, *_):
        if not self._busy:
            self.changed.emit()

    def period(self) -> tuple[date | None, date | None]:
        if self.combo.currentIndex() == self.ALL_TIME:
            return None, None
        a, b = self.start_edit.date().toPyDate(), self.end_edit.date().toPyDate()
        return (a, b) if a <= b else (b, a)


def _kpi_row(specs: list[tuple[str, str, str]]) -> tuple[QHBoxLayout, list[StatCard]]:
    row = QHBoxLayout()
    row.setSpacing(10)
    cards = []
    for label, tone, icon in specs:
        card = StatCard(tr(label), "0", "", tone, icon, compact=True)
        cards.append(card)
        row.addWidget(card, 1)
    return row, cards


def _score_text(s: pr.PersonSummary) -> str:
    return pr.fmt_pct(s.score)


# ============================================================================= one person
class PerformanceDialog(QDialog):
    """Daily performance, activities, attendance and tasks of one worker or farmer, with reports."""

    def __init__(self, store, person, current_user, settings=None, parent=None):
        super().__init__(parent)
        self.store, self.person, self.user, self.settings = store, person, current_user, settings
        self.kind = kind_of(person)
        self.edited = False
        self.setWindowTitle(f"{tr('Performance & activity')} - {person.full_name}")
        self.setModal(True)
        self.setMinimumWidth(960)
        self.resize(1120, int(min(780, _screen_height(self) * 0.9)))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(10)

        # ---- header
        head = QHBoxLayout()
        head.setSpacing(12)
        pic = QLabel()
        pic.setStyleSheet("background: transparent;")
        pic.setPixmap(person_avatar(person, 52))
        head.addWidget(pic)
        role = pr.person_role(self.kind, person) or ""
        title = QLabel(f"<span style='font-size:15pt;font-weight:800;color:#142B1D;'>{_esc(person.full_name)}</span><br>"
                       f"<span style='color:#647569;font-size:9pt;'>{_esc(role)}</span>")
        title.setStyleSheet("background: transparent;")
        head.addWidget(title, 1)
        if self.kind == "worker":
            head.addWidget(StatusBadge(person.status), 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(head)

        self.period = PeriodBar()
        self.period.changed.connect(self.refresh)
        outer.addWidget(self.period)

        kpis, self.cards = _kpi_row([
            ("Attendance", "green", "check"), ("Hours Worked", "blue", "clock"),
            ("Productivity", "mint", "trend"), ("Performance Rating", "peach", "leaf"),
            ("Tasks Done", "pink", "task"), ("Overall Score", "lime", "percent"),
        ])
        outer.addLayout(kpis)

        # ---- tab chips + pages
        self.pages = QStackedWidget()
        names = ["Daily performance", "Activities", "Attendance"] + (["Assigned tasks"] if self.kind == "worker" else [])
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self._chips: list[QPushButton] = []
        for i, name in enumerate(names):
            btn = QPushButton(tr(name))
            btn.setObjectName("chip")
            btn.setProperty("active", i == 0)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, idx=i: self._show_page(idx))
            self._chips.append(btn)
            chips.addWidget(btn)
        chips.addStretch()
        outer.addLayout(chips)

        self.daily_table = make_table(pr.DAILY_HEADERS, stretch=(5, 6, 11))
        self.pages.addWidget(self._panel("Daily performance", "trend", self.daily_table))

        self.act_table = make_table(["Date", "Activity", "Category", "Location", "Linked task", "Hours",
                                     "Done / Target", "Progress", "Rating", "Work completed", "Remarks"], stretch=(1, 9))
        if current_user.can("edit"):
            self.act_table.doubleClicked.connect(lambda *_: self._edit(ActivityLog, self.act_table))
        self.pages.addWidget(self._panel("Activities & performance records", "task", self.act_table,
                                         self._toolbar(ActivityLog, self.act_table, "+ Add activity")))

        self.att_table = make_table(["Date", "Status", "Check-in", "Check-out", "Hours", "Notes"], stretch=(5,))
        if current_user.can("edit"):
            self.att_table.doubleClicked.connect(lambda *_: self._edit(AttendanceRecord, self.att_table))
        self.pages.addWidget(self._panel("Attendance record", "check", self.att_table,
                                         self._toolbar(AttendanceRecord, self.att_table, "+ Add attendance")))

        self.task_table = None
        if self.kind == "worker":
            self.task_table = make_table(["Task", "Category", "Location", "Due date", "Status", "Progress"], stretch=(0,))
            self.pages.addWidget(self._panel("Assigned tasks and progress", "worker", self.task_table))
        outer.addWidget(self.pages, 1)

        self.note = QLabel("")
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        outer.addWidget(self.note)

        # ---- bottom buttons
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        bottom.addStretch()
        export = QPushButton(tr("Export report (PDF / Excel)"))
        export.setToolTip(tr("Save this person's detailed report for the chosen period"))
        export.setEnabled(current_user.can("export"))
        export.clicked.connect(self.export_report)
        bottom.addWidget(export)
        close = QPushButton(tr("Close"))
        close.setObjectName("primary")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        bottom.addWidget(close)
        outer.addLayout(bottom)

        self.refresh()

    # ---- building blocks
    def _panel(self, title: str, icon: str, table: QTableWidget, toolbar: QHBoxLayout | None = None) -> Panel:
        panel = Panel(tr(title), icon)
        if toolbar is not None:
            panel.body.addLayout(toolbar)
        panel.body.addWidget(table, 1)
        return panel

    def _toolbar(self, cls, table: QTableWidget, add_text: str) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(8)
        bar.addStretch()
        add = QPushButton(tr(add_text))
        add.setObjectName("primary")
        add.setEnabled(self.user.can("create"))
        add.clicked.connect(lambda *_: self._add(cls))
        edit = QPushButton(tr("Edit"))
        edit.setEnabled(self.user.can("edit"))
        edit.clicked.connect(lambda *_: self._edit(cls, table))
        delete = QPushButton(tr("Delete"))
        delete.setObjectName("danger")
        delete.setEnabled(self.user.can("delete"))
        delete.clicked.connect(lambda *_: self._delete(cls, table))
        for b in (add, edit, delete):
            bar.addWidget(b)
        return bar

    def _show_page(self, idx: int) -> None:
        self.pages.setCurrentIndex(idx)
        for i, b in enumerate(self._chips):
            b.setProperty("active", i == idx)
            b.style().unpolish(b)
            b.style().polish(b)

    # ---- data
    def _fixed(self) -> dict:
        if self.kind == "worker":
            return {"worker_id": self.person.id, "farmer_id": None}
        return {"farmer_id": self.person.id, "worker_id": None, "task_id": None}

    def _add(self, cls) -> None:
        if save_entity(self, self.store, cls, None, fixed=self._fixed()):
            self.edited = True
            self.refresh()

    def _selected(self, cls, table: QTableWidget):
        row = table.currentRow()
        item = table.item(row, 0) if row >= 0 else None
        if item is None:
            QMessageBox.information(self, tr("Select a record"), tr("Please select a row first."))
            return None
        return self.store.repo(cls).get(item.data(Qt.ItemDataRole.UserRole))

    def _edit(self, cls, table: QTableWidget) -> None:
        rec = self._selected(cls, table)
        if rec is None:
            return
        fixed = {"worker_id": rec.worker_id, "farmer_id": rec.farmer_id}
        if cls is ActivityLog and self.kind == "farmer":
            fixed["task_id"] = None
        if save_entity(self, self.store, cls, rec, fixed=fixed):
            self.edited = True
            self.refresh()

    def _delete(self, cls, table: QTableWidget) -> None:
        rec = self._selected(cls, table)
        if rec is None:
            return
        ask = QMessageBox.question(self, tr("Delete record"), f"{tr('Delete')} '{rec.summary()}'?\n{tr('This cannot be undone.')}")
        if ask != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.repo(cls).delete(rec.id)
        except Exception as exc:
            QMessageBox.critical(self, tr("Database error"), str(exc))
            return
        self.edited = True
        self.refresh()

    def _data(self):
        return (self.store.repo(AttendanceRecord).all(), self.store.repo(ActivityLog).all(),
                self.store.repo(Task).all())

    def refresh(self) -> None:
        start, end = self.period.period()
        attendance, logs, tasks = self._data()
        pid = self.person.id
        s = pr.summarize(self.kind, pid, attendance, logs, tasks, start, end)
        c = self.cards
        c[0].set_values(pr.fmt_pct(s.attendance_pct), f"{s.present + s.late + s.half_day} of {s.days_recorded - s.on_leave} days")
        c[1].set_values(pr.fmt_num(s.hours, 1), f"{s.activities} activit{'y' if s.activities == 1 else 'ies'}")
        c[2].set_values(pr.fmt_pct(s.productivity), f"{s.units_done:g} of {s.units_target:g} units")
        c[3].set_values("—" if s.rating is None else f"{s.rating:.1f} / 5", "Average rating")
        c[4].set_values(f"{s.tasks_done} / {s.tasks_assigned}" if self.kind == "worker" else "—",
                        f"{s.tasks_overdue} overdue" if self.kind == "worker" else "Workers only")
        c[5].set_values(_score_text(s), "Combined")

        days = pr.daily_rows(self.kind, pid, attendance, logs, start, end)
        fill_table(self.daily_table, pr.daily_table(days)[::-1], color_col=1)          # newest day first

        mine_logs = sorted((g for g in logs if getattr(g, f"{self.kind}_id") == pid
                            and (start is None or g.log_date >= start) and (end is None or g.log_date <= end)),
                           key=lambda g: g.log_date, reverse=True)
        fill_table(self.act_table, [[f"{g.log_date:%Y-%m-%d}", g.activity, g.category, g.location or "",
                                     self.store.label("tasks", g.task_id) if g.task_id else "",
                                     pr.fmt_num(float(g.hours_spent or 0), 1),
                                     f"{g.units_completed:g} / {g.target_units:g} {g.unit or ''}".strip(),
                                     f"{g.progress_pct or 0}%", g.rating, g.work_completed or "", g.remarks or ""]
                                    for g in mine_logs], ids=[g.id for g in mine_logs])

        mine_att = sorted((a for a in attendance if getattr(a, f"{self.kind}_id") == pid
                           and (start is None or a.work_date >= start) and (end is None or a.work_date <= end)),
                          key=lambda a: a.work_date, reverse=True)
        fill_table(self.att_table, [[f"{a.work_date:%Y-%m-%d}", a.status, a.check_in or "", a.check_out or "",
                                     pr.fmt_num(float(a.hours_worked or 0), 1), a.notes or ""] for a in mine_att],
                   ids=[a.id for a in mine_att], color_col=1)

        if self.task_table is not None:
            trows = pr.task_rows(self.kind, pid, tasks, logs, start, end)
            fill_table(self.task_table, [[t.title, t.category, t.location, f"{t.due_date:%Y-%m-%d}",
                                          "Overdue" if late else t.status, ""] for t, _, late in trows], color_col=4)
            for r, (_, pct, _) in enumerate(trows):
                self.task_table.setCellWidget(r, 5, progress_cell(pct))
        total = len(days)
        self.note.setText(f"{total} day(s) with records in this period. Productivity = units completed / target; "
                          "attendance counts Present, Late and half of Half days (leave excluded).")

    # ---- report
    def build_document(self):
        start, end = self.period.period()
        attendance, logs, tasks = self._data()
        return pr.build_individual_doc(self.kind, self.person, self.store.label, attendance, logs, tasks, start, end,
                                       user=self.user, farm=_farm_name(self.settings))

    def export_report(self) -> None:
        name = (self.person.full_name or "person").strip().replace(" ", "_")
        export_document(self, title=f"{self.person.full_name} performance report",
                        build_doc=lambda _cards: self.build_document(),
                        default_name=f"{self.kind}_performance_{name}", formats=("pdf", "xlsx"))


# ============================================================================= whole team
class TeamReportDialog(QDialog):
    """Overall report for all workers or all farmers: ranking, daily totals, PDF / Excel export."""

    def __init__(self, store, kind: str, current_user, settings=None, parent=None):
        super().__init__(parent)
        self.store, self.kind, self.user, self.settings = store, kind, current_user, settings
        self.edited = False
        self.noun = "Workers" if kind == "worker" else "Farmers"
        self.setWindowTitle(f"{tr(self.noun)} - {tr('overall performance report')}")
        self.setModal(True)
        self.setMinimumWidth(980)
        self.resize(1160, int(min(800, _screen_height(self) * 0.92)))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(10)
        outer.addWidget(QLabel(f"<span style='font-size:15pt;font-weight:800;color:#142B1D;'>{tr(self.noun)} "
                               f"{tr('overall performance report')}</span>"))

        self.period = PeriodBar()
        self.period.changed.connect(self.refresh)
        outer.addWidget(self.period)

        kpis, self.cards = _kpi_row([
            (self.noun, "green", "worker" if kind == "worker" else "farmer"), ("Attendance", "mint", "check"),
            ("Hours Worked", "blue", "clock"), ("Productivity", "peach", "trend"),
            ("Avg Rating", "pink", "leaf"), ("Overall Score", "lime", "percent"),
        ])
        outer.addLayout(kpis)

        self.rank_table = make_table(pr.TEAM_HEADERS, stretch=(0, 1), min_height=200)
        self.rank_table.doubleClicked.connect(lambda *_: self.open_selected())
        panel = Panel(f"{tr(self.noun)} {tr('ranked by overall score')}", "check")
        panel.body.addWidget(self.rank_table, 1)
        outer.addWidget(panel, 3)

        self.day_table = make_table(["Date", "People recorded", "Attendance", "Hours", "Activities", "Units done",
                                     "Productivity", "Avg rating"], min_height=150)
        panel2 = Panel(tr("Daily team performance"), "trend")
        panel2.body.addWidget(self.day_table, 1)
        outer.addWidget(panel2, 2)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        hint = QLabel(tr("Double-click a row to open that person's detailed performance."))
        hint.setObjectName("muted")
        bottom.addWidget(hint, 1)
        open_btn = QPushButton(tr("Open selected"))
        open_btn.clicked.connect(self.open_selected)
        bottom.addWidget(open_btn)
        export = QPushButton(tr("Export report (PDF / Excel)"))
        export.setEnabled(current_user.can("export"))
        export.clicked.connect(self.export_report)
        bottom.addWidget(export)
        close = QPushButton(tr("Close"))
        close.setObjectName("primary")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        bottom.addWidget(close)
        outer.addLayout(bottom)

        self._ranked: list = []
        self.refresh()

    def _people(self):
        cls = Worker if self.kind == "worker" else Farmer
        return sorted(self.store.repo(cls).all(), key=lambda p: (p.full_name or "").lower())

    def _data(self):
        return (self.store.repo(AttendanceRecord).all(), self.store.repo(ActivityLog).all(),
                self.store.repo(Task).all())

    def refresh(self) -> None:
        start, end = self.period.period()
        attendance, logs, tasks = self._data()
        people = self._people()
        rows = pr.team_rows(self.kind, people, attendance, logs, tasks, start, end)
        self._ranked = [p for p, _ in rows]
        fill_table(self.rank_table, pr.team_table(self.kind, rows))
        sums = [s for _, s in rows]
        counted = sum(s.days_recorded - s.on_leave for s in sums)
        attended = sum(s.present + s.late + 0.5 * s.half_day for s in sums)
        c = self.cards
        c[0].set_values(str(len(rows)), "In this report")
        c[1].set_values(pr.fmt_pct(round(attended / counted * 100, 1) if counted else None), "Team attendance")
        c[2].set_values(pr.fmt_num(sum(s.hours for s in sums), 1), "Total hours")
        c[3].set_values(pr.fmt_pct(pr._mean(s.productivity for s in sums)), "Average")
        rating = pr._mean(s.rating for s in sums)
        c[4].set_values("—" if rating is None else f"{rating:.1f} / 5", "Average rating")
        c[5].set_values(pr.fmt_pct(pr._mean(s.score for s in sums)), "Combined")
        doc = pr.build_team_doc(self.kind, people, attendance, logs, tasks, start, end)
        day = next((s for s in doc.sections if s.heading == "Daily team performance"), None)
        fill_table(self.day_table, day.rows[::-1] if day else [])

    def open_selected(self) -> None:
        row = self.rank_table.currentRow()
        if row < 0 or row >= len(self._ranked):
            QMessageBox.information(self, tr("Select a record"), tr("Please select a row first."))
            return
        dlg = PerformanceDialog(self.store, self._ranked[row], self.user, self.settings, self)
        dlg.exec()
        if dlg.edited:
            self.edited = True
            self.refresh()

    def build_document(self):
        start, end = self.period.period()
        attendance, logs, tasks = self._data()
        return pr.build_team_doc(self.kind, self._people(), attendance, logs, tasks, start, end,
                                 user=self.user, farm=_farm_name(self.settings))

    def export_report(self) -> None:
        export_document(self, title=f"{self.noun} overall performance report",
                        build_doc=lambda _cards: self.build_document(),
                        default_name=f"{self.kind}s_overall_performance", formats=("pdf", "xlsx"))
