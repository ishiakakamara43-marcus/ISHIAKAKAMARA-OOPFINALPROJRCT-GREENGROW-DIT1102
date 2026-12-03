"""Farm Calendar page matching GreenGrow Reference Image 3."""
from __future__ import annotations

import calendar
import csv
from collections import defaultdict
from datetime import date

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..models import CalendarEvent, Entity, Task
from .charts import DonutChart
from .dialogs import save_entity
from .export_dialog import export_records, selected_ids
from .pages import write_csv
from .icons import PageHeader, make_pixmap
from .widgets import Panel, StatCard, StatusBadge

CAT_COLORS = {
    "Farming Task": ("#DCF6E5", "#146C34", "#169B46"),
    "Harvest": ("#DDECFB", "#1C5FA6", "#2563EB"),
    "Maintenance": ("#EDE3FC", "#6836B8", "#7C3AED"),
    "Training": ("#FEF0D7", "#B46308", "#F59E0B"),
    "Meeting": ("#DFF5F3", "#0F766E", "#14B8A6"),
    "Inspection": ("#FDE2E2", "#BD2B2B", "#EF4444"),
    "Other": ("#E9EFEA", "#4A5B50", "#647569"),
}


class _DayCell(QFrame):
    clicked = pyqtSignal(date)
    double_clicked = pyqtSignal(date)

    def __init__(self, day_date: date, in_month: bool, is_today: bool, is_selected: bool, events: list[CalendarEvent], parent=None):
        super().__init__(parent)
        self._date = day_date
        self.setObjectName("calCell")
        self.setProperty("today", is_today)
        self.setProperty("selected", is_selected)
        self.setProperty("muted", not in_month)
        self.setMinimumHeight(68)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(3)

        num = QLabel(str(day_date.day))
        if is_today:
            num.setStyleSheet(
                "background: #169B46; color: #FFFFFF; border-radius: 9px; "
                "padding: 1px 6px; font-weight: 800; font-size: 8.5pt;"
            )
            num.setFixedHeight(20)
        else:
            col = "#1F2E24" if in_month else "#A0B0A6"
            num.setStyleSheet(f"background: transparent; color: {col}; font-weight: 700; font-size: 8.5pt;")
        lay.addWidget(num, 0, Qt.AlignmentFlag.AlignLeft)

        for ev in events[:2]:
            bg, fg, dot = CAT_COLORS.get(ev.category, CAT_COLORS["Other"])
            chip = QLabel(f"● {ev.title[:16]}")
            chip.setToolTip(f"{ev.title} ({ev.category})\n{ev.event_time or ''} · {ev.location or ''}")
            chip.setStyleSheet(
                f"background: {bg}; color: {fg}; border-radius: 5px; "
                f"padding: 1px 5px; font-size: 7.5pt; font-weight: 600;"
            )
            lay.addWidget(chip)
        if len(events) > 2:
            more = QLabel(f"+{len(events) - 2} more")
            more.setStyleSheet("background: transparent; color: #169B46; font-size: 7pt; font-weight: 700;")
            lay.addWidget(more)
        lay.addStretch()

    def mousePressEvent(self, event) -> None:
        self.clicked.emit(self._date)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        self.double_clicked.emit(self._date)
        super().mouseDoubleClickEvent(event)


class CalendarPage(QScrollArea):
    changed = pyqtSignal()

    def __init__(self, store, current_user, parent=None):
        super().__init__(parent)
        self.store = store
        self.current_user = current_user
        today = date.today()
        self._year = today.year
        self._month = today.month
        self._selected_date = today
        self._search = ""

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        body = QWidget()
        body.setObjectName("page")
        self.setWidget(body)

        root = QVBoxLayout(body)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(12)

        root.addWidget(
            PageHeader(
                "Farm Calendar",
                "Manage Your Farm Schedule and Activities",
                "Plan Ahead,\nFarm Better!",
                "calendar",
            )
        )

        # ---- 5 KPI Cards + Add Event Button ----
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.stats = {
            "total": StatCard("Total Events", "0", "", "green", "calendar"),
            "done": StatCard("Completed", "0", "", "peach", "check"),
            "upcoming": StatCard("Upcoming", "0", "", "blue", "clock"),
            "overdue": StatCard("Overdue", "0", "", "pink", "alert"),
            "activities": StatCard("Farm Activities", "0", "", "mint", "crop"),
        }
        for card in self.stats.values():
            kpi_row.addWidget(card, 1)

        self.add_btn = QPushButton("  + Add Event")
        self.add_btn.setObjectName("primary")
        self.add_btn.setMinimumHeight(48)
        self.add_btn.setMinimumWidth(130)
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.setEnabled(self.current_user.can("create"))
        self.add_btn.clicked.connect(self.add_event)
        kpi_row.addWidget(self.add_btn)
        root.addLayout(kpi_row)

        # ---- Middle Row: Monthly Calendar / List View (Left) + Upcoming Events & Legend (Right) ----
        mid = QHBoxLayout()
        mid.setSpacing(12)

        cal_panel = Panel("", None)
        # Replace default empty header with month navigation & view toggle
        prev_btn = QPushButton("‹")
        prev_btn.setFixedWidth(32)
        prev_btn.clicked.connect(self._prev_month)
        next_btn = QPushButton("›")
        next_btn.setFixedWidth(32)
        next_btn.clicked.connect(self._next_month)
        self.month_lbl = QLabel()
        self.month_lbl.setStyleSheet("font-size: 13pt; font-weight: 800; color: #14532D; background: transparent;")
        today_btn = QPushButton("Today")
        today_btn.clicked.connect(self._go_today)

        self.month_view_btn = QPushButton("Month")
        self.month_view_btn.setObjectName("chip")
        self.month_view_btn.setProperty("active", True)
        self.month_view_btn.clicked.connect(lambda: self._switch_view(0))
        self.list_view_btn = QPushButton("List")
        self.list_view_btn.setObjectName("chip")
        self.list_view_btn.setProperty("active", False)
        self.list_view_btn.clicked.connect(lambda: self._switch_view(1))

        cal_panel.header_layout.insertWidget(0, prev_btn)
        cal_panel.header_layout.insertWidget(1, next_btn)
        cal_panel.header_layout.insertWidget(2, self.month_lbl)
        cal_panel.header_layout.addWidget(today_btn)
        cal_panel.header_layout.addWidget(self.month_view_btn)
        cal_panel.header_layout.addWidget(self.list_view_btn)

        self.view_stack = QStackedWidget()

        # Page 0: Month grid
        grid_holder = QWidget()
        grid_holder.setStyleSheet("background: transparent;")
        self.cal_grid_layout = QVBoxLayout(grid_holder)
        self.cal_grid_layout.setContentsMargins(0, 0, 0, 0)
        self.cal_grid_layout.setSpacing(4)
        self.view_stack.addWidget(grid_holder)

        # Page 1: List CRUD view
        list_holder = QWidget()
        list_holder.setStyleSheet("background: transparent;")
        ll = QVBoxLayout(list_holder)
        ll.setContentsMargins(0, 0, 0, 0)
        l_bar = QHBoxLayout()
        edit_btn = QPushButton("Edit")
        edit_btn.setEnabled(self.current_user.can("edit"))
        edit_btn.clicked.connect(self.edit_selected)
        done_btn = QPushButton("Mark Completed")
        done_btn.setEnabled(self.current_user.can("edit"))
        done_btn.clicked.connect(self.mark_completed)
        del_btn = QPushButton("Delete")
        del_btn.setObjectName("danger")
        del_btn.setEnabled(self.current_user.can("delete"))
        del_btn.clicked.connect(self.delete_selected)
        exp_btn = QPushButton("Export")
        exp_btn.setToolTip("Export to PDF or Word (selected events or all events)")
        exp_btn.clicked.connect(self.export_csv)
        l_bar.addStretch()
        for b in (edit_btn, done_btn, del_btn, exp_btn):
            l_bar.addWidget(b)
        ll.addLayout(l_bar)

        self.table = QTableWidget()
        headers = CalendarEvent.columns()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        if self.current_user.can("edit"):
            self.table.doubleClicked.connect(self.edit_selected)
        ll.addWidget(self.table)
        self.view_stack.addWidget(list_holder)

        cal_panel.body.addWidget(self.view_stack)
        mid.addWidget(cal_panel, 7)

        # Right column: Upcoming Events + Legend
        right_col = QVBoxLayout()
        right_col.setSpacing(10)
        self.upcoming_panel = Panel("Upcoming Events", "calendar")
        right_col.addWidget(self.upcoming_panel, 1)

        legend_panel = Panel("Calendar Legend", "leaf")
        lgrid = QGridLayout()
        lgrid.setSpacing(6)
        for idx, (cat, (_, _, dot)) in enumerate(list(CAT_COLORS.items())[:6]):
            lbl = QLabel(f"<span style='color:{dot};font-size:11pt;'>●</span> {cat}")
            lbl.setStyleSheet("background: transparent; font-size: 8.5pt;")
            lgrid.addWidget(lbl, idx // 2, idx % 2)
        legend_panel.body.addLayout(lgrid)
        right_col.addWidget(legend_panel)

        mid.addLayout(right_col, 3)
        root.addLayout(mid)

        # ---- Bottom Row: Event Categories Donut | Selected Day Schedule | Recent Activities ----
        bot = QHBoxLayout()
        bot.setSpacing(12)

        donut_panel = Panel("Event Categories", "reports")
        self.donut = DonutChart("Total Events")
        donut_panel.body.addWidget(self.donut)
        bot.addWidget(donut_panel, 3)

        self.schedule_panel = Panel("Today's Schedule", "clock")
        bot.addWidget(self.schedule_panel, 4)

        self.recent_panel = Panel("Recent Activities", "check")
        bot.addWidget(self.recent_panel, 3)

        root.addLayout(bot)
        self.refresh()

    def set_filter(self, text: str) -> None:
        self._search = text
        self.refresh()

    def _switch_view(self, index: int) -> None:
        self.view_stack.setCurrentIndex(index)
        for i, btn in enumerate((self.month_view_btn, self.list_view_btn)):
            btn.setProperty("active", i == index)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _prev_month(self) -> None:
        if self._month == 1:
            self._year -= 1
            self._month = 12
        else:
            self._month -= 1
        self.refresh()

    def _next_month(self) -> None:
        if self._month == 12:
            self._year += 1
            self._month = 1
        else:
            self._month += 1
        self.refresh()

    def _go_today(self) -> None:
        t = date.today()
        self._year, self._month, self._selected_date = t.year, t.month, t
        self.refresh()

    def _select_day(self, day_date: date) -> None:
        self._selected_date = day_date
        self._year, self._month = day_date.year, day_date.month
        self.refresh()

    def _on_day_double_click(self, day_date: date) -> None:
        self._selected_date = day_date
        if not self.current_user.can("create"):
            return
        self.add_event(default_date=day_date)

    def refresh(self) -> None:
        events: list[CalendarEvent] = self.store.repo(CalendarEvent).search(self._search)
        tasks = self.store.repo(Task).all()
        today = date.today()

        completed = sum(1 for e in events if e.status == "Completed")
        overdue = sum(1 for e in events if e.is_overdue(today))
        upcoming_cnt = sum(1 for e in events if e.status == "Upcoming" and not e.is_overdue(today))

        self.stats["total"].set_values(str(len(events)), f"{calendar.month_abbr[self._month]} {self._year}")
        self.stats["done"].set_values(str(completed), "Finished events")
        self.stats["upcoming"].set_values(str(upcoming_cnt), "Scheduled ahead")
        self.stats["overdue"].set_values(str(overdue), "Needs attention" if overdue else "On track")
        self.stats["activities"].set_values(str(len(tasks)), "Linked farm tasks")

        self.month_lbl.setText(f"{calendar.month_name[self._month]} {self._year}")

        # Rebuild month grid
        while self.cal_grid_layout.count():
            item = self.cal_grid_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                Panel._clear_layout(item.layout())

        events_by_day: dict[date, list[CalendarEvent]] = defaultdict(list)
        for ev in events:
            events_by_day[ev.event_date].append(ev)

        grid = QGridLayout()
        grid.setSpacing(4)
        for col, day_name in enumerate(("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")):
            hdr = QLabel(day_name)
            hdr.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hdr.setStyleSheet(
                "background: #EAF7EE; color: #14532D; font-weight: 700; "
                "padding: 6px; border-radius: 6px; font-size: 8.5pt;"
            )
            grid.addWidget(hdr, 0, col)

        cal = calendar.Calendar(firstweekday=6)  # Sunday first (matches reference image)
        weeks = cal.monthdatescalendar(self._year, self._month)
        for r_idx, week in enumerate(weeks, start=1):
            for c_idx, day_dt in enumerate(week):
                cell = _DayCell(
                    day_dt,
                    in_month=(day_dt.month == self._month),
                    is_today=(day_dt == today),
                    is_selected=(day_dt == self._selected_date),
                    events=events_by_day.get(day_dt, []),
                )
                cell.clicked.connect(self._select_day)
                cell.double_clicked.connect(self._on_day_double_click)
                grid.addWidget(cell, r_idx, c_idx)
        self.cal_grid_layout.addLayout(grid)

        # Populate List view table
        ordered = sorted(events, key=lambda e: e.event_date)
        fields = CalendarEvent.visible_fields()
        self.table.setRowCount(len(ordered))
        for r, ev in enumerate(ordered):
            for c, spec in enumerate(fields):
                val = Entity.format_value(spec, getattr(ev, spec.name))
                item = QTableWidgetItem(val)
                if c == 0:
                    item.setData(Qt.ItemDataRole.UserRole, ev.id)
                self.table.setItem(r, c, item)

        # Upcoming Events sidebar
        self.upcoming_panel.clear_content()
        up_list = sorted([e for e in events if e.status != "Completed"], key=lambda e: e.event_date)[:5]
        for ev in up_list:
            row = QHBoxLayout()
            row.setSpacing(8)
            dt_box = QLabel(f"<span style='font-size:7pt;font-weight:700;color:#169B46;'>{ev.event_date:%b}</span><br><b style='font-size:11pt;color:#14532D;'>{ev.event_date.day:02d}</b>")
            dt_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
            dt_box.setFixedSize(40, 40)
            dt_box.setStyleSheet("background: #E7F7EC; border-radius: 8px;")
            info = QLabel(f"<b>{ev.title}</b><br><span style='color:#647569;font-size:8pt;'>{ev.location or ev.category}</span>")
            info.setStyleSheet("background: transparent;")
            badge = StatusBadge(ev.priority)
            row.addWidget(dt_box)
            row.addWidget(info, 1)
            row.addWidget(badge)
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(row)
            self.upcoming_panel.body.addWidget(wrap)
        if not up_list:
            self.upcoming_panel.body.addWidget(QLabel("No upcoming events."))
        self.upcoming_panel.body.addStretch()

        # Donut chart
        all_events = self.store.repo(CalendarEvent).all()
        cat_counts = defaultdict(int)
        for e in all_events:
            cat_counts[e.category] += 1
        self.donut.set_data(list(cat_counts.items()), center_value=str(len(all_events)), center_label="Total Events")

        # Selected Day's Schedule
        self.schedule_panel.title_lbl.setText(f"Schedule – {self._selected_date:%B %d, %Y}")
        self.schedule_panel.clear_content()
        day_events = events_by_day.get(self._selected_date, [])
        for ev in day_events:
            row = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(make_pixmap("clock", 16, "#169B46"))
            ic.setStyleSheet("background: transparent;")
            t_lbl = QLabel(f"<b>{ev.event_time or 'All Day'}</b>")
            t_lbl.setFixedWidth(68)
            t_lbl.setStyleSheet("background: transparent; color: #14532D;")
            info = QLabel(f"<b>{ev.title}</b><br><span style='color:#647569;font-size:8pt;'>{ev.location or ev.category}</span>")
            info.setStyleSheet("background: transparent;")
            row.addWidget(ic)
            row.addWidget(t_lbl)
            row.addWidget(info, 1)
            row.addWidget(StatusBadge(ev.priority))
            if self.current_user.can("edit"):
                ed = QPushButton("Edit")
                ed.setObjectName("cardEditBtn")
                ed.clicked.connect(lambda _=False, e=ev: self._edit_event_obj(e))
                row.addWidget(ed)
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(row)
            self.schedule_panel.body.addWidget(wrap)
        if not day_events:
            self.schedule_panel.body.addWidget(QLabel("No events on this date. Double-click any day to add one."))
        self.schedule_panel.body.addStretch()

        # Recent activities
        self.recent_panel.clear_content()
        for ev in sorted(events, key=lambda e: e.event_date, reverse=True)[:4]:
            row = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(make_pixmap("check" if ev.status == "Completed" else "calendar", 16, "#169B46"))
            ic.setStyleSheet("background: transparent;")
            lbl = QLabel(f"<b>{ev.title}</b><br><span style='color:#647569;font-size:8pt;'>{ev.event_date:%d %b %Y} · {ev.status}</span>")
            lbl.setStyleSheet("background: transparent;")
            row.addWidget(ic)
            row.addWidget(lbl, 1)
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(row)
            self.recent_panel.body.addWidget(wrap)
        self.recent_panel.body.addStretch()

    def add_event(self, _checked: bool = False, default_date: date | None = None) -> None:
        if save_entity(self, self.store, CalendarEvent):
            self.changed.emit()

    def _edit_event_obj(self, ev: CalendarEvent) -> None:
        if save_entity(self, self.store, CalendarEvent, ev):
            self.changed.emit()

    def _selected_table_event(self) -> CalendarEvent | None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select an event", "Please select an event row first.")
            return None
        return self.store.repo(CalendarEvent).get(self.table.item(row, 0).data(Qt.ItemDataRole.UserRole))

    def edit_selected(self, *_) -> None:
        ev = self._selected_table_event()
        if ev:
            self._edit_event_obj(ev)

    def mark_completed(self) -> None:
        ev = self._selected_table_event()
        if not ev:
            return
        ev.status = "Completed"
        self.store.repo(CalendarEvent).update(ev)
        self.changed.emit()

    def delete_selected(self) -> None:
        ev = self._selected_table_event()
        if not ev:
            return
        ask = QMessageBox.question(self, "Delete event", f"Delete '{ev.summary()}'?\nThis cannot be undone.")
        if ask == QMessageBox.StandardButton.Yes:
            self.store.repo(CalendarEvent).delete(ev.id)
            self.changed.emit()

    def export_csv(self) -> None:
        """Export calendar events to PDF / Word (or CSV): the highlighted rows, or all events."""
        events = sorted(self.store.repo(CalendarEvent).all(), key=lambda e: e.event_date)
        ids = set(selected_ids(self.table))
        fields = CalendarEvent.visible_fields()

        def rows_of(objs):
            return [[Entity.format_value(s, getattr(ev, s.name)) for s in fields] for ev in objs]

        export_records(
            self, title="Calendar Events", headers=CalendarEvent.columns(), all_rows=rows_of(events),
            selected_rows=rows_of([e for e in events if e.id in ids]), default_name="calendar_events",
            user=self.current_user, csv_writer=write_csv, record_title_col=0)
