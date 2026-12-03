"""Restyled CRUD & Visual Entity pages matching the GreenGrow reference screens.

Demonstrates OOP Template Method inheritance in the UI layer:
  EntityPage -> GreenhousesPage, FieldsPage, CropsPage, TasksPage,
                HarvestPage, ClimatePage, WorkersPage, FarmersPage
"""
from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..models import (
    ClimateReading,
    Crop,
    Entity,
    FarmField,
    Farmer,
    Greenhouse,
    Harvest,
    Task,
    Worker,
)
from .charts import ArcGauge, BarChart, DonutChart, GroupedBarChart, LineChart
from .dialogs import save_entity
from .export_dialog import export_records, selected_ids
from .icons import PageHeader, make_avatar, person_avatar, make_crop_artwork, make_pixmap, make_plot_artwork, load_crop_image, photo_card_label, crop_photo_label
from ..services import images as user_images
from .notify_dialog import NotifyDialog
from .people_performance import PerformanceDialog, TeamReportDialog
from ..models import ActivityLog, AttendanceRecord
from ..services import people_reports as people_rep
from .detail_view import ClickableFrame, EntityDetailDialog, PersonProfileDialog
from .widgets import Panel, ProgressRow, StatCard, StatusBadge


def table_rows(store, cls, items):
    """Convert objects to display strings (shared by tables and CSV export)."""
    rows = []
    fields = cls.visible_fields()
    for item in items:
        cells = []
        for spec in fields:
            value = getattr(item, spec.name)
            cells.append(store.label(spec.ref, value) if spec.kind == "ref" else Entity.format_value(spec, value))
        rows.append(cells + item.extra_values())
    return rows


def write_csv(path, headers, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(headers)
        writer.writerows(rows)


HEALTH_SCORE = {"Healthy": 95, "Good": 85, "Growing": 75, "Needs attention": 50, "At risk": 25}


class EntityPage(QScrollArea):
    """Base CRUD page with PageHeader, KPI cards, search, table, and RBAC."""

    changed = pyqtSignal()

    BANNER_SUBTITLE = "Manage and monitor your farm records"
    BANNER_TAGLINE = "Grow Smarter,\nFarm Better!"
    BANNER_ICON = "leaf"
    BADGE_COLUMNS: set[str] = {"status", "health", "stage", "grade"}
    AVATAR_COLUMN: str | None = None
    TABLE_HIDDEN: set[str] = set()      # fields kept in forms / profiles / exports but not drawn as table columns

    def __init__(self, store, cls, settings_service, current_user, parent=None):
        super().__init__(parent)
        self.store = store
        self.cls = cls
        self.settings = settings_service
        self.current_user = current_user
        self._filter = ""
        self._chip_filter = "All"

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        self._body = QWidget()
        self._body.setObjectName("page")
        self.setWidget(self._body)

        self.root = QVBoxLayout(self._body)
        self.root.setContentsMargins(16, 12, 16, 16)
        self.root.setSpacing(12)

        self.root.addWidget(
            PageHeader(cls.TITLE, self.BANNER_SUBTITLE, self.BANNER_TAGLINE, self.BANNER_ICON)
        )

        # KPI cards row
        self.stats: list[StatCard] = []
        kpi_specs = self._kpi_specs()
        if kpi_specs:
            kpi_row = QHBoxLayout()
            kpi_row.setSpacing(10)
            for label, tone, ic in kpi_specs:
                card = StatCard(label, "0", "", tone, ic)
                self.stats.append(card)
                kpi_row.addWidget(card, 1)
            self.root.addLayout(kpi_row)

        # Optional pre-table visuals (e.g. Crop/Field cards, Climate gauges)
        self._build_top_section()

        # Main table panel
        self.table_panel = Panel(f"{cls.TITLE} Records", self.BANNER_ICON)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(f"Search {cls.TITLE.lower()}...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.set_filter)
        bar.addWidget(self.search, 2)

        self.add_btn = QPushButton("+ Add")
        self.add_btn.setObjectName("primary")
        self.add_btn.setEnabled(current_user.can("create"))
        self.add_btn.clicked.connect(self.add_item)

        self.edit_btn = QPushButton("Edit")
        self.edit_btn.setEnabled(current_user.can("edit"))
        self.edit_btn.clicked.connect(self.edit_item)

        self.del_btn = QPushButton("Delete")
        self.del_btn.setObjectName("danger")
        self.del_btn.setEnabled(current_user.can("delete"))
        self.del_btn.clicked.connect(self.delete_item)

        self.export_btn = QPushButton("Export")
        self.export_btn.setToolTip("Export to PDF or Word (selected rows or all records)")
        self.export_btn.clicked.connect(self.export)

        self._extra_toolbar_buttons(bar)
        for b in (self.add_btn, self.edit_btn, self.del_btn, self.export_btn):
            bar.addWidget(b)
        self.table_panel.body.addLayout(bar)

        self.table = QTableWidget()
        visible = cls.visible_fields()
        self._table_fields = [f for f in visible if f.name not in self.TABLE_HIDDEN]
        self._table_cols = [i for i, f in enumerate(visible) if f.name not in self.TABLE_HIDDEN] + \
            list(range(len(visible), len(visible) + len(cls.EXTRA_LABELS)))
        headers = ["#"] + [f.label for f in self._table_fields] + list(cls.EXTRA_LABELS)
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)   # Ctrl/Shift-click = several rows to export
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setMinimumHeight(210)
        if current_user.can("edit"):
            self.table.doubleClicked.connect(self.edit_item)
        if user_images.supports_profile_picture(cls):          # Workers / Farmers: click name, # or phone = profile
            self.table.cellClicked.connect(self._on_person_cell_clicked)
        self.table_panel.body.addWidget(self.table)

        self.count = QLabel()
        self.count.setObjectName("muted")
        self.table_panel.body.addWidget(self.count)
        self._place_table_panel()

        # Optional bottom analytics row
        self._build_bottom_section()
        self.refresh()

    # ---- Template hooks ----
    def _kpi_specs(self) -> list[tuple[str, str, str]]:
        return []

    def _build_top_section(self) -> None:
        pass

    def _place_table_panel(self) -> None:
        self.root.addWidget(self.table_panel)

    def _build_bottom_section(self) -> None:
        pass

    def _extra_toolbar_buttons(self, bar: QHBoxLayout) -> None:
        pass

    def _filter_items(self, items: list[Entity]) -> list[Entity]:
        return items

    def _refresh_visuals(self, all_items: list[Entity], filtered: list[Entity]) -> None:
        pass

    # ---- Core CRUD ----
    def set_filter(self, text: str) -> None:
        self._filter = text
        self.refresh()

    def refresh(self) -> None:
        all_items = self.store.repo(self.cls).all()
        items = self._filter_items(self.store.repo(self.cls).search(self._filter))
        rows = table_rows(self.store, self.cls, items)
        fields = self._table_fields

        self.table.setRowCount(len(rows))
        for r, (item, cells) in enumerate(zip(items, rows)):
            cells = [cells[i] for i in self._table_cols]
            idx_cell = QTableWidgetItem(str(r + 1))
            idx_cell.setData(Qt.ItemDataRole.UserRole, item.id)
            idx_cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            if user_images.supports_profile_picture(self.cls):
                idx_cell.setToolTip("Click to view profile")
            self.table.setItem(r, 0, idx_cell)
            for c, text in enumerate(cells, start=1):
                fname = fields[c - 1].name if c - 1 < len(fields) else ""
                if fname in self.BADGE_COLUMNS and text:
                    wrap = QWidget()
                    wrap.setStyleSheet("background: transparent;")
                    wl = QHBoxLayout(wrap)
                    wl.setContentsMargins(4, 2, 4, 2)
                    wl.addWidget(StatusBadge(text))
                    self.table.setCellWidget(r, c, wrap)
                elif fname == self.AVATAR_COLUMN and text:
                    wrap = QWidget()
                    wrap.setStyleSheet("background: transparent;")
                    wl = QHBoxLayout(wrap)
                    wl.setContentsMargins(4, 2, 4, 2)
                    wl.setSpacing(6)
                    av = QLabel()
                    if user_images.supports_profile_picture(self.cls):
                        av.setPixmap(person_avatar(item, 28))      # the person's own picture (whole), or initials
                        for w_ in (wrap, av):                      # clicks fall through to the table row, so the
                            w_.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)  # row is selected (blue)
                        wrap.setToolTip("Click to view profile")
                    else:
                        av.setPixmap(make_avatar(text, 24))
                    av.setStyleSheet("background: transparent;")
                    nm = QLabel(f"<b>{text}</b>")
                    nm.setStyleSheet("background: transparent;")
                    if user_images.supports_profile_picture(self.cls):
                        nm.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                    wl.addWidget(av)
                    wl.addWidget(nm, 1)
                    self.table.setCellWidget(r, c, wrap)
                else:
                    self.table.setItem(r, c, QTableWidgetItem(text if text else "—"))
            self.table.setRowHeight(r, 36)
        self.count.setText(f"Showing {len(rows)} of {len(all_items)} record(s)")
        self._refresh_visuals(all_items, items)

    def _selected(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select a record", "Please select a row first.")
            return None
        return self.store.repo(self.cls).get(self.table.item(row, 0).data(Qt.ItemDataRole.UserRole))

    def add_item(self) -> None:
        if save_entity(self, self.store, self.cls):
            self.changed.emit()

    def edit_item(self, *_) -> None:
        item = self._selected()
        if item and save_entity(self, self.store, self.cls, item):
            self.changed.emit()

    def _show_details(self, item) -> None:
        """Open the large-picture detail window for a clicked card."""
        dlg = EntityDetailDialog(self.store, item, self.current_user, self.settings, self)
        dlg.exec()
        if dlg.edited:
            self.changed.emit()

    def _on_person_cell_clicked(self, row: int, col: int) -> None:
        names = [f.name for f in self._table_fields]
        clickable = {0} | {1 + names.index(n) for n in ("full_name", "phone") if n in names}
        if col not in clickable or self.table.item(row, 0) is None:
            return
        if QApplication.keyboardModifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            return                                  # Ctrl/Shift-click is for selecting several rows, not opening a profile
        person = self.store.repo(self.cls).get(self.table.item(row, 0).data(Qt.ItemDataRole.UserRole))
        if person is not None:
            self._show_profile(person)

    def _show_profile(self, item=None) -> None:
        """Open the individual profile (picture + details) of a worker or farmer."""
        item = item if item is not None else self._selected()
        if item is None:
            return
        dlg = PersonProfileDialog(self.store, item, self.current_user, self.settings, self)
        dlg.exec()
        if dlg.edited:
            self.changed.emit()

    def _open_notify(self, noun: str, default_text) -> None:
        """Notify dialog for Workers / Farmers: pick one or all, Email or WhatsApp, edit the message, Send."""
        row = self.table.currentRow()
        selected = None
        if row >= 0 and self.table.item(row, 0) is not None:
            selected = self.store.repo(self.cls).get(self.table.item(row, 0).data(Qt.ItemDataRole.UserRole))
        people = sorted(self.store.repo(self.cls).all(), key=lambda p: (p.full_name or "").lower())
        if not people:
            QMessageBox.information(self, f"Notify {noun}", f"There are no {noun.lower()} to notify yet.")
            return
        NotifyDialog(self.store, self.current_user, people, noun, default_text, selected, self).exec()

    def _performance_buttons(self, bar: QHBoxLayout, kind: str) -> None:
        """'Performance' (selected person: daily performance, activities, attendance) and 'Reports' (whole team)."""
        perf = QPushButton("Performance")
        perf.setToolTip("Daily performance, activities, attendance and reports for the selected person")
        perf.clicked.connect(lambda *_: self._open_performance())
        rep = QPushButton("Reports")
        rep.setToolTip("Overall performance report for everyone, with PDF / Excel export")
        rep.clicked.connect(lambda *_: self._open_team_report(kind))
        bar.addWidget(perf)
        bar.addWidget(rep)

    def _open_performance(self, item=None) -> None:
        item = item if item is not None else self._selected()
        if item is None:
            return
        dlg = PerformanceDialog(self.store, item, self.current_user, self.settings, self)
        dlg.exec()
        if dlg.edited:
            self.changed.emit()

    def _open_team_report(self, kind: str) -> None:
        dlg = TeamReportDialog(self.store, kind, self.current_user, self.settings, self)
        dlg.exec()
        if dlg.edited:
            self.changed.emit()

    def _recorded_metrics(self, kind: str, people) -> dict:
        """Last-30-days attendance / productivity / rating taken from the recorded attendance and activity logs."""
        start, end = people_rep.default_period(30)
        att, logs = self.store.repo(AttendanceRecord).all(), self.store.repo(ActivityLog).all()
        tasks = self.store.repo(Task).all()
        sums = [people_rep.summarize(kind, p.id, att, logs, tasks, start, end) for p in people]
        counted = sum(s.days_recorded - s.on_leave for s in sums)
        attended = sum(s.present + s.late + 0.5 * s.half_day for s in sums)
        return {
            "attendance": round(attended / counted * 100) if counted else None,
            "productivity": people_rep._mean(s.productivity for s in sums),
            "rating": people_rep._mean(s.rating for s in sums),
            "logged": sum(1 for s in sums if s.activities),
            "hours": sum(s.hours for s in sums),
        }

    def _profile_button(self, bar: QHBoxLayout) -> None:
        btn = QPushButton("View Profile")
        btn.setToolTip("Open the selected person's profile and picture")
        btn.clicked.connect(lambda *_: self._show_profile())
        bar.addWidget(btn)

    def _edit_specific(self, item) -> None:
        if save_entity(self, self.store, self.cls, item):
            self.changed.emit()

    def delete_item(self) -> None:
        item = self._selected()
        if not item:
            return
        ask = QMessageBox.question(self, "Delete record", f"Delete '{item.summary()}'?\nThis cannot be undone.")
        if ask == QMessageBox.StandardButton.Yes:
            try:
                self.store.repo(self.cls).delete(item.id)
                self.store.load_all()
                user_images.clear_override(user_images.entity_slot(item))  # drop the record's own picture
                self.changed.emit()
            except Exception as exc:
                QMessageBox.critical(self, "Database error", str(exc))

    def export(self) -> None:
        """Export to PDF / Word (or CSV): the highlighted rows, or every record in the list."""
        items = self._filter_items(self.store.repo(self.cls).search(self._filter))
        ids = set(selected_ids(self.table))
        chosen = [i for i in items if i.id in ids]
        export_records(
            self, title=self.cls.TITLE or self.cls.TABLE, headers=self.cls.columns(),
            all_rows=table_rows(self.store, self.cls, items), selected_rows=table_rows(self.store, self.cls, chosen),
            default_name=self.cls.TABLE, user=self.current_user, csv_writer=write_csv)


# ============================================================================
# 1. Greenhouses Page
# ============================================================================
class GreenhousesPage(EntityPage):
    BANNER_SUBTITLE = "Monitor controlled-environment structures and crops"
    BANNER_TAGLINE = "Smart Greenhouses,\nSteady Yields!"
    BANNER_ICON = "greenhouse"

    def _kpi_specs(self):
        return [
            ("Total Greenhouses", "green", "greenhouse"),
            ("Total Area", "peach", "area"),
            ("Active", "mint", "check"),
            ("Preparing", "blue", "clock"),
            ("Maintenance", "pink", "alert"),
            ("Crops Grown", "lime", "crop"),
        ]

    def _build_top_section(self):
        self.cards_panel = Panel("Our Greenhouses", "greenhouse")
        self.root.addWidget(self.cards_panel)

    def _refresh_visuals(self, all_items, filtered):
        area = sum(g.area_sqm for g in all_items)
        active = sum(1 for g in all_items if g.status == "Active")
        prep = sum(1 for g in all_items if g.status == "Preparing")
        maint = sum(1 for g in all_items if g.status == "Maintenance")
        crops = [c for c in self.store.repo(Crop).all() if (c.location or "").upper().startswith("GH")]

        self.stats[0].set_values(str(len(all_items)), "Protected structures")
        self.stats[1].set_values(f"{area:,.0f} m²", f"{area / 10000:.2f} ha")
        self.stats[2].set_values(str(active), f"{round(active / max(1, len(all_items)) * 100)}% active")
        self.stats[3].set_values(str(prep), "In preparation")
        self.stats[4].set_values(str(maint), "Under service")
        self.stats[5].set_values(str(len(crops)), "Active plantings")

        self.cards_panel.clear_content()
        grid = QGridLayout()
        grid.setSpacing(10)
        for idx, g in enumerate(filtered[:4]):
            card = ClickableFrame()
            card.setObjectName("subcard")
            card.clicked.connect(lambda obj=g: self._show_details(obj))
            cl = QVBoxLayout(card)
            cl.setContentsMargins(8, 8, 8, 8)
            cl.setSpacing(6)

            art = photo_card_label("greenhouse", g.code, 90, slot=user_images.entity_slot(g))
            cl.addWidget(art)

            top = QHBoxLayout()
            t = QLabel(f"<b>{g.name}</b><br><span style='color:#647569;font-size:8pt;'>{g.code}</span>")
            t.setStyleSheet("background: transparent;")
            top.addWidget(t, 1)
            top.addWidget(StatusBadge(g.status))
            cl.addLayout(top)

            det = QLabel(f"Area: <b>{g.area_sqm:,.0f} m²</b><br>Focus: <b>{g.crop_focus or 'Mixed'}</b>")
            det.setStyleSheet("font-size: 8.5pt; color: #364B3E; background: transparent;")
            cl.addWidget(det)

            if self.current_user.can("edit"):
                ed = QPushButton("Edit")
                ed.setObjectName("cardEditBtn")
                ed.clicked.connect(lambda _=False, obj=g: self._edit_specific(obj))
                cl.addWidget(ed)
            grid.addWidget(card, 0, idx)
        if not filtered:
            self.cards_panel.body.addWidget(QLabel("No greenhouses match your filter."))
        else:
            self.cards_panel.body.addLayout(grid)


# ============================================================================
# 2. Fields Page (matches Reference Image 12)
# ============================================================================
class FieldsPage(EntityPage):
    BANNER_SUBTITLE = "Monitor · Manage · Optimize your open farmland"
    BANNER_TAGLINE = "Healthy Fields,\nBountiful Harvests!"
    BANNER_ICON = "field"

    def _kpi_specs(self):
        return [
            ("Total Fields", "green", "field"),
            ("Total Area", "peach", "area"),
            ("Active Fields", "mint", "check"),
            ("Crops Planted", "blue", "crop"),
            ("Avg Yield", "pink", "trend"),
            ("Field Health", "lime", "leaf"),
        ]

    def _build_top_section(self):
        top = QHBoxLayout()
        top.setSpacing(12)
        self.cards_panel = Panel("Our Fields", "field")
        self.perf_panel = Panel("Field Performance", "reports")
        self.perf_chart = GroupedBarChart()
        self.perf_panel.body.addWidget(self.perf_chart)
        top.addWidget(self.cards_panel, 7)
        top.addWidget(self.perf_panel, 4)
        self.root.addLayout(top)

    def _build_bottom_section(self):
        bot = QHBoxLayout()
        bot.setSpacing(12)

        self.soil_panel = Panel("Soil Conditions", "climate")
        self.donut_panel = Panel("Crop Distribution", "crop")
        self.crop_donut = DonutChart("Fields")
        self.donut_panel.body.addWidget(self.crop_donut)

        bot.addWidget(self.soil_panel, 5)
        bot.addWidget(self.donut_panel, 4)
        self.root.addLayout(bot)

    def _refresh_visuals(self, all_items, filtered):
        crops = self.store.repo(Crop).all()
        harvests = self.store.repo(Harvest).all()
        readings = sorted(self.store.repo(ClimateReading).all(), key=lambda r: r.recorded_at)
        area_ha = sum(f.area_sqm for f in all_items) / 10000.0
        active = sum(1 for f in all_items if f.status == "Active")
        total_t = sum(h.quantity_kg for h in harvests) / 1000.0
        avg_y = total_t / max(area_ha, 0.1)
        healthy_pct = round(
            sum(1 for c in crops if c.health in ("Healthy", "Good")) / max(1, len(crops)) * 100
        )

        self.stats[0].set_values(str(len(all_items)), "Registered fields")
        self.stats[1].set_values(f"{area_ha:.1f} ha", f"{sum(f.area_sqm for f in all_items):,.0f} m²")
        self.stats[2].set_values(str(active), f"{round(active / max(1, len(all_items)) * 100)}% active")
        self.stats[3].set_values(str(len(crops)), "Crops growing")
        self.stats[4].set_values(f"{avg_y:.1f} t/ha", "Harvest average")
        self.stats[5].set_values(f"{healthy_pct}%", "Excellent" if healthy_pct >= 80 else "Good")

        # Visual field cards
        self.cards_panel.clear_content()
        grid = QGridLayout()
        grid.setSpacing(8)
        for idx, f in enumerate(filtered[:4]):
            card = ClickableFrame()
            card.setObjectName("subcard")
            card.clicked.connect(lambda obj=f: self._show_details(obj))
            cl = QVBoxLayout(card)
            cl.setContentsMargins(7, 7, 7, 7)
            cl.setSpacing(4)

            art = photo_card_label("field", f.code, 70, 170, slot=user_images.entity_slot(f))
            cl.addWidget(art)

            top = QHBoxLayout()
            nm = QLabel(f"<b>{f.name}</b>")
            nm.setStyleSheet("background: transparent;")
            top.addWidget(nm, 1)
            top.addWidget(StatusBadge(f.status))
            cl.addLayout(top)

            info = QLabel(f"Code: {f.code}<br>Area: {f.area_sqm / 10000:.2f} ha<br>Soil: {f.soil_type} Soil")
            info.setStyleSheet("font-size: 8pt; color: #4A5F52; background: transparent;")
            cl.addWidget(info)

            at_field = [c for c in crops if (c.location or "").strip().lower() == f.code.strip().lower()]
            if at_field:   # real crop health growing on this field
                health_val = round(sum(HEALTH_SCORE.get(c.health, 70) for c in at_field) / len(at_field))
            else:
                health_val = 0   # nothing planted on this field yet
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(health_val)
            bar.setTextVisible(False)
            cl.addWidget(bar)

            if self.current_user.can("edit"):
                ed = QPushButton("Edit")
                ed.setObjectName("cardEditBtn")
                ed.clicked.connect(lambda _=False, obj=f: self._edit_specific(obj))
                cl.addWidget(ed)
            grid.addWidget(card, 0, idx)
        if filtered:
            self.cards_panel.body.addLayout(grid)
        else:
            self.cards_panel.body.addWidget(QLabel("No fields found."))

        # Performance chart: each field's real area vs the expected yield of the crops planted on it
        shown = all_items[:5]
        labels = [f.code for f in shown]
        areas = [round(f.area_sqm / 1000.0, 1) for f in shown]
        yields_t = [
            round(sum(c.expected_yield_kg for c in crops
                      if (c.location or "").strip().lower() == f.code.strip().lower()) / 1000.0, 2)
            for f in shown
        ]
        self.perf_chart.set_data(
            labels,
            [("Area (k m²)", "#18B24E", areas), ("Crop yield (t)", "#2D8CF0", yields_t)],
        )

        # Soil conditions gauges
        self.soil_panel.clear_content()
        last = readings[-1] if readings else None
        g_row = QHBoxLayout()
        g_row.addWidget(ArcGauge("Temp", last.temperature_c if last else None, 0, 50, "°C", "#EF4444"))
        g_row.addWidget(ArcGauge("Humidity", last.humidity_pct if last else None, 0, 100, "%", "#2D8CF0"))
        g_row.addWidget(ArcGauge("pH", last.ph if last else None, 0, 14, "", "#F59E0B"))
        g_row.addWidget(ArcGauge("Moisture", last.soil_moisture_pct if last else None, 0, 100, "%", "#18B24E"))
        self.soil_panel.body.addLayout(g_row)

        # Crop distribution donut
        by_crop = defaultdict(float)
        for c in crops:
            by_crop[c.name] += max(1.0, c.expected_yield_kg)
        self.crop_donut.set_data(list(by_crop.items()), center_value=str(len(all_items)), center_label="Fields")


# ============================================================================
# 3. Crops & Varieties Page (matches Reference Image 11)
# ============================================================================
class CropsPage(EntityPage):
    BANNER_SUBTITLE = "Manage Your Crops for a Bountiful Harvest"
    BANNER_TAGLINE = "Healthy Crops,\nHigher Yields!"
    BANNER_ICON = "crop"

    def _kpi_specs(self):
        return [
            ("Total Crops", "green", "crop"),
            ("Varieties", "peach", "leaf"),
            ("Expected Yield", "mint", "harvest"),
            ("Healthy Crops", "blue", "check"),
            ("Harvested", "pink", "reports"),
            ("Avg Progress", "lime", "clock"),
        ]

    def _build_top_section(self):
        # Health filter chips
        chip_row = QHBoxLayout()
        chip_row.setSpacing(6)
        self._health_btns: dict[str, QPushButton] = {}
        for h in ("All", "Healthy", "Good", "Growing", "Needs attention", "At risk"):
            btn = QPushButton(h)
            btn.setObjectName("chip")
            btn.setProperty("active", h == "All")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, val=h: self._pick_health(val))
            self._health_btns[h] = btn
            chip_row.addWidget(btn)
        chip_row.addStretch()
        self.root.addLayout(chip_row)

        self.cards_panel = Panel("Crop Cards Overview", "crop")
        self.root.addWidget(self.cards_panel)

    def _build_bottom_section(self):
        bot = QHBoxLayout()
        bot.setSpacing(12)
        d_panel = Panel("Crop Distribution", "crop")
        self.donut = DonutChart("Crops")
        d_panel.body.addWidget(self.donut)

        p_panel = Panel("Expected vs Harvested Yield (kg)", "reports")
        self.prod_chart = GroupedBarChart()
        p_panel.body.addWidget(self.prod_chart)

        bot.addWidget(d_panel, 4)
        bot.addWidget(p_panel, 6)
        self.root.addLayout(bot)

    def _pick_health(self, val: str) -> None:
        self._chip_filter = val
        for k, b in self._health_btns.items():
            b.setProperty("active", k == val)
            b.style().unpolish(b)
            b.style().polish(b)
        self.refresh()

    def _filter_items(self, items):
        if self._chip_filter == "All":
            return items
        return [c for c in items if c.health == self._chip_filter]

    def _refresh_visuals(self, all_items, filtered):
        harvests = self.store.repo(Harvest).all()
        varieties = len({c.variety for c in all_items if c.variety})
        exp_yield = sum(c.expected_yield_kg for c in all_items)
        healthy = round(sum(1 for c in all_items if c.health in ("Healthy", "Good")) / max(1, len(all_items)) * 100)
        harv_kg = sum(h.quantity_kg for h in harvests)
        avg_prog = round(sum(c.progress_percent() for c in all_items) / max(1, len(all_items)))

        self.stats[0].set_values(str(len(all_items)), "Active crops")
        self.stats[1].set_values(str(varieties), "Distinct varieties")
        self.stats[2].set_values(f"{exp_yield:,.0f} kg", "Projected total")
        self.stats[3].set_values(f"{healthy}%", "Healthy & Good")
        self.stats[4].set_values(f"{harv_kg:,.0f} kg", "Recorded harvests")
        self.stats[5].set_values(f"{avg_prog}%", "Growth cycle")

        # Visual crop cards (up to 6 in 3x2 or 6-across grid)
        self.cards_panel.clear_content()
        if filtered:
            grid = QGridLayout()
            grid.setSpacing(10)
            cols = 3   # always 3 equal columns, so every card keeps the same size under every filter
            for c in range(cols):
                grid.setColumnStretch(c, 1)
            for idx, crop in enumerate(filtered[:6]):
                card = ClickableFrame()
                card.setObjectName("subcard")
                card.clicked.connect(lambda obj=crop: self._show_details(obj))
                cl = QVBoxLayout(card)
                cl.setContentsMargins(8, 8, 8, 8)
                cl.setSpacing(5)

                art = crop_photo_label(crop.name, slot=user_images.entity_slot(crop))
                cl.addWidget(art)

                hdr = QHBoxLayout()
                nm = QLabel(f"<b>{crop.name}</b><br><span style='color:#647569;font-size:8pt;'>Variety: {crop.variety or 'Standard'} · {crop.location}</span>")
                nm.setStyleSheet("background: transparent;")
                hdr.addWidget(nm, 1)
                hdr.addWidget(StatusBadge(crop.health), 0, Qt.AlignmentFlag.AlignTop)
                cl.addLayout(hdr)

                pct = crop.progress_percent()
                prow = QHBoxLayout()
                bar = QProgressBar()
                bar.setRange(0, 100)
                bar.setValue(pct)
                bar.setTextVisible(False)
                prow.addWidget(bar, 1)
                prow.addWidget(QLabel(f"<b>{pct}%</b>"))
                cl.addLayout(prow)

                dates = QLabel(
                    f"Planted: {crop.planted_on:%b %d, %Y}  ·  Harvest: {crop.expected_harvest:%b %d, %Y} ({crop.days_to_harvest()}d)"
                )
                dates.setStyleSheet("font-size: 8pt; color: #54695B; background: transparent;")
                cl.addWidget(dates)

                if self.current_user.can("edit"):
                    ed = QPushButton("Edit Crop")
                    ed.setObjectName("cardEditBtn")
                    ed.clicked.connect(lambda _=False, obj=crop: self._edit_specific(obj))
                    cl.addWidget(ed)
                grid.addWidget(card, idx // cols, idx % cols)
            self.cards_panel.body.addLayout(grid)
        else:
            self.cards_panel.body.addWidget(QLabel("No crops match the current filter."))

        # Donut by stage
        by_stage = defaultdict(int)
        for c in all_items:
            by_stage[c.stage] += 1
        self.donut.set_data(list(by_stage.items()), center_value=str(len(all_items)), center_label="Crops")

        # Expected vs Harvested per crop
        harv_map = defaultdict(float)
        for h in harvests:
            harv_map[h.crop_id] += h.quantity_kg
        labels = [c.name for c in all_items[:6]]
        exp_vals = [c.expected_yield_kg for c in all_items[:6]]
        act_vals = [harv_map.get(c.id, 0.0) for c in all_items[:6]]
        self.prod_chart.set_data(
            labels,
            [("Harvested (kg)", "#18B24E", act_vals), ("Expected (kg)", "#2D8CF0", exp_vals)],
        )


# ============================================================================
# 4. Tasks Page
# ============================================================================
class TasksPage(EntityPage):
    BANNER_SUBTITLE = "Organize daily farm duties and track completion"
    BANNER_TAGLINE = "Stay Organized,\nGrow Stronger!"
    BANNER_ICON = "task"

    def _kpi_specs(self):
        return [
            ("Total Tasks", "green", "task"),
            ("Pending", "peach", "clock"),
            ("Scheduled", "blue", "calendar"),
            ("Completed", "mint", "check"),
            ("Overdue", "pink", "alert"),
            ("Completion Rate", "lime", "percent"),
        ]

    def _build_top_section(self):
        row = QHBoxLayout()
        row.setSpacing(6)
        self._status_btns: dict[str, QPushButton] = {}
        for st in ("All", "Pending", "Scheduled", "Done"):
            b = QPushButton(st)
            b.setObjectName("chip")
            b.setProperty("active", st == "All")
            b.clicked.connect(lambda _=False, v=st: self._pick_status(v))
            self._status_btns[st] = b
            row.addWidget(b)
        row.addStretch()
        self.root.addLayout(row)

    def _extra_toolbar_buttons(self, bar: QHBoxLayout):
        done_btn = QPushButton("Mark Done")
        done_btn.setEnabled(self.current_user.can("edit"))
        done_btn.clicked.connect(self._mark_done)
        bar.addWidget(done_btn)

    def _build_bottom_section(self):
        p = Panel("Tasks by Category", "task")
        self.donut = DonutChart("Tasks")
        p.body.addWidget(self.donut)
        self.root.addWidget(p)

    def _pick_status(self, val: str):
        self._chip_filter = val
        for k, b in self._status_btns.items():
            b.setProperty("active", k == val)
            b.style().unpolish(b)
            b.style().polish(b)
        self.refresh()

    def _filter_items(self, items):
        if self._chip_filter == "All":
            return items
        return [t for t in items if t.status == self._chip_filter]

    def _mark_done(self):
        t = self._selected()
        if not t:
            return
        t.status = "Done"
        self.store.repo(Task).update(t)
        self.changed.emit()

    def _refresh_visuals(self, all_items, filtered):
        today = date.today()
        pending = sum(1 for t in all_items if t.status == "Pending")
        sched = sum(1 for t in all_items if t.status == "Scheduled")
        done = sum(1 for t in all_items if t.status == "Done")
        overdue = sum(1 for t in all_items if t.status != "Done" and t.due_date < today)
        rate = round(done / max(1, len(all_items)) * 100)

        self.stats[0].set_values(str(len(all_items)), "All farm tasks")
        self.stats[1].set_values(str(pending), "Awaiting action")
        self.stats[2].set_values(str(sched), "Planned ahead")
        self.stats[3].set_values(str(done), "Finished")
        self.stats[4].set_values(str(overdue), "Past due date")
        self.stats[5].set_values(f"{rate}%", "Overall progress")

        by_cat = defaultdict(int)
        for t in all_items:
            by_cat[t.category] += 1
        self.donut.set_data(list(by_cat.items()), center_value=str(len(all_items)), center_label="Tasks")


# ============================================================================
# 5. Harvest Page (matches Reference Image 10)
# ============================================================================
class HarvestPage(EntityPage):
    BANNER_SUBTITLE = "Track and Manage Your Harvest Records"
    BANNER_TAGLINE = "Harvest More,\nGrow Prosper!"
    BANNER_ICON = "harvest"

    # ---- Responsive fit (Harvest screen only) --------------------------------------------------
    # The six KPI cards used to sit in one fixed row, whose combined minimum width was wider than the
    # display area and pushed the page into a horizontal scrollbar. They now wrap (6 -> 3 -> 2 -> 1
    # per row) as the window narrows, and the two charts stack when space is tight. Nothing is removed.
    _KPI_GAP = 10
    _STACK_CHARTS_BELOW = 640
    _kpi_grid = None
    _kpi_cols = 0
    _bot_layout = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._make_kpi_grid()
        self._fit_to_width()

    def _make_kpi_grid(self) -> None:
        """Swap the single-row KPI layout for a grid holding the very same cards."""
        for i in range(self.root.count()):
            lay = self.root.itemAt(i).layout()
            if lay is not None and self.stats and lay.indexOf(self.stats[0]) >= 0:
                while lay.count():
                    lay.takeAt(0)
                self.root.takeAt(i)
                grid = QGridLayout()
                grid.setHorizontalSpacing(self._KPI_GAP)
                grid.setVerticalSpacing(self._KPI_GAP)
                self.root.insertLayout(i, grid)
                self._kpi_grid = grid
                return

    def _fit_to_width(self) -> None:
        if self._kpi_grid is None:
            return
        m = self.root.contentsMargins()
        avail = self.viewport().width() - m.left() - m.right()
        if avail <= 0:
            avail = 10_000                      # not shown yet: keep the normal single row
        card_w = max((c.minimumSizeHint().width() for c in self.stats), default=0)
        cols = 1
        for n in (6, 3, 2):
            if n * card_w + (n - 1) * self._KPI_GAP <= avail:
                cols = n
                break
        if cols != self._kpi_cols:
            grid = self._kpi_grid
            while grid.count():
                grid.takeAt(0)
            for c in range(6):
                grid.setColumnStretch(c, 1 if c < cols else 0)
            for i, card in enumerate(self.stats):
                grid.addWidget(card, i // cols, i % cols)
            self._kpi_cols = cols

        if self._bot_layout is not None:
            from PyQt6.QtWidgets import QBoxLayout
            want = (QBoxLayout.Direction.TopToBottom if avail < self._STACK_CHARTS_BELOW
                    else QBoxLayout.Direction.LeftToRight)
            if self._bot_layout.direction() != want:
                self._bot_layout.setDirection(want)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_to_width()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._fit_to_width()

    def _kpi_specs(self):
        return [
            ("Total Harvests", "green", "harvest"),
            ("Harvested Qty", "peach", "inventory"),
            ("Crops Harvested", "mint", "crop"),
            ("Grade A Share", "blue", "check"),
            ("Total Revenue", "pink", "finance"),
            ("Avg Yield / Entry", "lime", "reports"),
        ]

    def _build_bottom_section(self):
        bot = QHBoxLayout()
        bot.setSpacing(12)
        self._bot_layout = bot
        p1 = Panel("Crop Production (kg)", "reports")
        self.bar_chart = BarChart(unit="kg")
        p1.body.addWidget(self.bar_chart)

        p2 = Panel("Harvest Revenue Trend", "finance")
        self.line_chart = LineChart()
        p2.body.addWidget(self.line_chart)

        bot.addWidget(p1, 5)
        bot.addWidget(p2, 5)
        self.root.addLayout(bot)

    def _refresh_visuals(self, all_items, filtered):
        money = self.settings.format_money
        total_kg = sum(h.quantity_kg for h in all_items)
        rev = sum(h.revenue for h in all_items)
        crop_ids = {h.crop_id for h in all_items}
        grade_a = round(sum(1 for h in all_items if h.grade == "A") / max(1, len(all_items)) * 100)
        avg_kg = total_kg / max(1, len(all_items))

        self.stats[0].set_values(str(len(all_items)), "Recorded entries")
        self.stats[1].set_values(f"{total_kg:,.0f} kg", f"{total_kg / 1000:.2f} tons")
        self.stats[2].set_values(str(len(crop_ids)), "Distinct crops")
        self.stats[3].set_values(f"{grade_a}%", "Top quality")
        self.stats[4].set_values(money(rev), "Gross harvest sales")
        self.stats[5].set_values(f"{avg_kg:,.0f} kg", "Per harvest")

        by_crop = defaultdict(float)
        for h in all_items:
            c = self.store.repo(Crop).get(h.crop_id)
            by_crop[c.name if c else "Crop"] += h.quantity_kg
        self.bar_chart.set_data(sorted(by_crop.items(), key=lambda kv: kv[1], reverse=True)[:6], unit="kg")

        ordered = sorted(all_items, key=lambda h: h.harvested_on)[-8:]
        self.line_chart.set_series(
            [
                ("Quantity (kg)", "#18B24E", [h.quantity_kg for h in ordered]),
                ("Revenue", "#F59E0B", [h.revenue for h in ordered]),
            ],
            xlabels=[h.harvested_on.strftime("%d %b") for h in ordered],
        )
        self._fit_to_width()          # card text changed -> re-check how many cards fit per row


# ============================================================================
# 6. Climate Monitoring Page (matches Reference Image 9)
# ============================================================================
class ClimatePage(EntityPage):
    BANNER_SUBTITLE = "Monitor and Manage Your Farm Environment"
    BANNER_TAGLINE = "Optimal Climate,\nHigher Yields!"
    BANNER_ICON = "climate"

    def _kpi_specs(self):
        return [
            ("Temperature", "green", "climate"),
            ("Humidity", "blue", "droplet"),
            ("Soil Moisture", "peach", "droplet"),
            ("Soil pH", "mint", "flask"),
            ("Light Intensity", "pink", "sun"),
            ("CO₂ Levels", "lime", "greenhouse"),
        ]

    def _build_top_section(self):
        row = QHBoxLayout()
        row.setSpacing(12)

        self.sensors_panel = Panel("Environmental Sensors", "climate")
        self.sensors_panel.header_layout.addWidget(StatusBadge("● Live Data", "green"))
        sgrid = QGridLayout()
        sgrid.setSpacing(8)
        self.g_temp = ArcGauge("Temperature", 24.5, 0, 50, "°C", "#EF4444", "0 – 50°C")
        self.g_hum = ArcGauge("Humidity", 68, 0, 100, "%", "#2D8CF0", "0 – 100%")
        self.g_moist = ArcGauge("Soil Moisture", 72, 0, 100, "%", "#18B24E", "0 – 100%")
        self.g_ph = ArcGauge("Soil pH", 6.1, 4, 8, "", "#8B5CF6", "4.0 – 8.0")
        self.g_light = ArcGauge("Light Intensity", 15200, 0, 50000, " lx", "#F59E0B", "0 – 50,000")
        self.g_co2 = ArcGauge("CO₂ Levels", 720, 0, 1200, " ppm", "#14B8A6", "0 – 1,200")
        for idx, g in enumerate((self.g_temp, self.g_hum, self.g_moist, self.g_ph, self.g_light, self.g_co2)):
            sgrid.addWidget(g, idx // 3, idx % 3)
        self.sensors_panel.body.addLayout(sgrid)

        trend_panel = Panel("Climate Trends (Recent Readings)", "reports")
        self.trend_chart = LineChart()
        self.trend_chart.setMinimumHeight(210)
        trend_panel.body.addWidget(self.trend_chart)

        row.addWidget(self.sensors_panel, 5)
        row.addWidget(trend_panel, 5)
        self.root.addLayout(row)

    def _refresh_visuals(self, all_items, filtered):
        ordered = sorted(all_items, key=lambda r: r.recorded_at)
        if ordered:
            last = ordered[-1]
            self.stats[0].set_values(f"{last.temperature_c:.1f}°C", "Latest sensor")
            self.stats[1].set_values(f"{last.humidity_pct:.0f}%", "Relative humidity")
            self.stats[2].set_values(f"{last.soil_moisture_pct:.0f}%", "Root zone")
            self.stats[3].set_values(f"{last.ph:.1f}", "Ideal" if 5.8 <= last.ph <= 7.0 else "Check")
            self.stats[4].set_values(f"{last.light_lux:,.0f} lx", "PAR light")
            self.stats[5].set_values(f"{last.co2_ppm:.0f} ppm", "Normal")

            self.g_temp.set_reading(last.temperature_c)
            self.g_hum.set_reading(last.humidity_pct)
            self.g_moist.set_reading(last.soil_moisture_pct)
            self.g_ph.set_reading(last.ph)
            self.g_light.set_reading(last.light_lux)
            self.g_co2.set_reading(last.co2_ppm)

            recent = ordered[-10:]
            self.trend_chart.set_series(
                [
                    ("Temp (°C)", "#EF4444", [r.temperature_c for r in recent]),
                    ("Humidity (%)", "#2D8CF0", [r.humidity_pct for r in recent]),
                    ("Soil Moisture (%)", "#18B24E", [r.soil_moisture_pct for r in recent]),
                ],
                xlabels=[r.recorded_at.strftime("%H:%M") for r in recent],
            )
        else:
            for st in self.stats:
                st.set_values("—", "No readings")
            for g in (self.g_temp, self.g_hum, self.g_moist, self.g_ph, self.g_light, self.g_co2):
                g.set_reading(None)
            self.trend_chart.set_series([], xlabels=[])


# ============================================================================
# 7. Workers Page (matches Reference Image 7)
# ============================================================================
class WorkersPage(EntityPage):
    BANNER_SUBTITLE = "Manage farm staff, roles, wages, and attendance"
    BANNER_TAGLINE = "Our Team,\nOur Strength!"
    BANNER_ICON = "worker"
    AVATAR_COLUMN = "full_name"
    TABLE_HIDDEN = {"hire_date", "employment_type", "address", "emergency_contact", "skills"}

    def _kpi_specs(self):
        return [
            ("Total Workers", "green", "worker"),
            ("Active Workers", "mint", "check"),
            ("On Leave", "pink", "clock"),
            ("Distinct Roles", "blue", "task"),
            ("Avg Daily Wage", "peach", "finance"),
            ("Attendance", "lime", "percent"),
        ]

    def _extra_toolbar_buttons(self, bar: QHBoxLayout):
        self._profile_button(bar)
        self._performance_buttons(bar, "worker")
        notify_btn = QPushButton("Notify Worker")
        notify_btn.setToolTip("Demonstrates Worker(Person, Notifiable) multiple-inheritance mixin")
        notify_btn.setEnabled(self.current_user.can("edit"))
        notify_btn.clicked.connect(self._notify_worker)
        bar.addWidget(notify_btn)

    def _build_bottom_section(self):
        bot = QHBoxLayout()
        bot.setSpacing(12)

        d_panel = Panel("Workers by Role", "worker")
        self.donut = DonutChart("Workers")
        d_panel.body.addWidget(self.donut)

        perf_panel = Panel("Worker Performance Overview", "check")
        self.perf_holder = QVBoxLayout()
        perf_panel.body.addLayout(self.perf_holder)

        bot.addWidget(d_panel, 5)
        bot.addWidget(perf_panel, 5)
        self.root.addLayout(bot)

    def _notify_worker(self):
        tasks_all = self.store.repo(Task).all()

        def default_text(w):
            if w is None:
                return "Hello {name}, this is a message from GreenGrow Farm."
            tasks = [t for t in tasks_all if t.worker_id == w.id and t.status != "Done"]
            return w.notification(tasks[0].title if tasks else "Daily farm check-in")

        self._open_notify("Workers", default_text)

    def _refresh_visuals(self, all_items, filtered):
        money = self.settings.format_money
        active = sum(1 for w in all_items if w.status == "Active")
        leave = len(all_items) - active
        roles = {w.job_title for w in all_items}
        avg_wage = sum(w.daily_wage for w in all_items) / max(1, len(all_items))
        att = round(active / max(1, len(all_items)) * 100)
        rec = self._recorded_metrics("worker", all_items)
        # real attendance from the daily records (last 30 days) once any exist, otherwise the active-workforce share
        att_shown = rec["attendance"] if rec["attendance"] is not None else att

        self.stats[0].set_values(str(len(all_items)), "Team members")
        self.stats[1].set_values(str(active), f"{att}% available")
        self.stats[2].set_values(str(leave), "Currently away")
        self.stats[3].set_values(str(len(roles)), "Job roles")
        self.stats[4].set_values(money(avg_wage, 2), "Per day")
        if rec["attendance"] is not None:
            self.stats[5].set_values(f"{att_shown}%", "Attendance, last 30 days")
        else:
            self.stats[5].set_values(f"{att}%", "Active workforce")

        by_role = defaultdict(int)
        for w in all_items:
            by_role[w.job_title] += 1
        self.donut.set_data(list(by_role.items()), center_value=str(len(all_items)), center_label="Workers")

        Panel._clear_layout(self.perf_holder)
        tasks = self.store.repo(Task).all()
        done = sum(1 for t in tasks if t.status == "Done")
        overdue = sum(1 for t in tasks if t.status != "Done" and t.due_date < date.today())
        assigned = [t for t in tasks if t.worker_id is not None]
        done_pct = round(done / max(1, len(tasks)) * 100)
        on_time = round((len(tasks) - overdue) / max(1, len(tasks)) * 100) if tasks else 0
        covered = round(len({t.worker_id for t in assigned}) / max(1, len(all_items)) * 100)
        rows = [("Attendance", att_shown), ("Task Completion", done_pct), ("Tasks On Time", on_time), ("Workers With Tasks", covered)]
        if rec["productivity"] is not None:
            rows.insert(1, ("Productivity", round(min(100, rec["productivity"]))))
        if rec["rating"] is not None:
            rows.insert(2 if rec["productivity"] is not None else 1, ("Performance Rating", round(rec["rating"] / 5 * 100)))
        for lbl, pct in rows:
            self.perf_holder.addWidget(ProgressRow(lbl, pct))
        self.perf_holder.addStretch()


# ============================================================================
# 8. Farmers Page (matches Reference Image 6)
# ============================================================================
class FarmersPage(EntityPage):
    BANNER_SUBTITLE = "Manage Your Farmers and Grow Together"
    BANNER_TAGLINE = "Empowering\nOur Farmers!"
    BANNER_ICON = "farmer"
    AVATAR_COLUMN = "full_name"
    TABLE_HIDDEN = {"farm_size_ha", "main_crops", "registered_on", "notes"}

    def _extra_toolbar_buttons(self, bar: QHBoxLayout):
        self._profile_button(bar)
        self._performance_buttons(bar, "farmer")
        notify_btn = QPushButton("Notify Farmers")
        notify_btn.setToolTip("Send an Email or WhatsApp message to one farmer or all farmers")
        notify_btn.setEnabled(self.current_user.can("edit"))
        notify_btn.clicked.connect(self._notify_farmers)
        bar.addWidget(notify_btn)

    def _notify_farmers(self):
        self._open_notify("Farmers", lambda f: "Hello {name}, this is a message from GreenGrow Farm."
                          if f is None else f"Hello {f.full_name}, this is a message from GreenGrow Farm.")

    def _kpi_specs(self):
        return [
            ("Total Farmers", "green", "farmer"),
            ("Registered Farms", "peach", "greenhouse"),
            ("Locations", "blue", "field"),
            ("With Email", "mint", "mail"),
            ("With Phone", "pink", "phone"),
            ("Network Health", "lime", "leaf"),
        ]

    def _build_bottom_section(self):
        bot = QHBoxLayout()
        bot.setSpacing(12)

        d_panel = Panel("Farmers by Location", "farmer")
        self.donut = DonutChart("Farmers")
        d_panel.body.addWidget(self.donut)

        p_panel = Panel("Farmer Network Metrics", "check")
        self.metrics_box = QVBoxLayout()
        p_panel.body.addLayout(self.metrics_box)

        bot.addWidget(d_panel, 5)
        bot.addWidget(p_panel, 5)
        self.root.addLayout(bot)

    def _refresh_visuals(self, all_items, filtered):
        locs = {f.location for f in all_items if f.location}
        farms = {f.farm_name for f in all_items if f.farm_name}
        with_email = sum(1 for f in all_items if f.email)
        with_phone = sum(1 for f in all_items if f.phone)

        self.stats[0].set_values(str(len(all_items)), "Member farmers")
        self.stats[1].set_values(str(len(farms)), "Active farms")
        self.stats[2].set_values(str(len(locs)), "Districts covered")
        self.stats[3].set_values(str(with_email), "Email reachable")
        self.stats[4].set_values(str(with_phone), "SMS/Call ready")
        contact_all = round(sum(1 for f in all_items if f.email and f.phone) / max(1, len(all_items)) * 100)
        self.stats[5].set_values(f"{contact_all}%", "Fully reachable")

        by_loc = defaultdict(int)
        for f in all_items:
            by_loc[f.location] += 1
        self.donut.set_data(list(by_loc.items()), center_value=str(len(all_items)), center_label="Farmers")

        Panel._clear_layout(self.metrics_box)
        contact_pct = round(with_phone / max(1, len(all_items)) * 100)
        email_pct = round(with_email / max(1, len(all_items)) * 100)
        loc_pct = round(sum(1 for f in all_items if f.location) / max(1, len(all_items)) * 100)
        farm_pct = round(sum(1 for f in all_items if f.farm_name) / max(1, len(all_items)) * 100)
        rows = [("Phone Coverage", contact_pct), ("Email Coverage", email_pct), ("Location Recorded", loc_pct), ("Farm Registered", farm_pct)]
        rec = self._recorded_metrics("farmer", all_items)
        if rec["attendance"] is not None:
            rows.append(("Attendance", rec["attendance"]))
        if rec["productivity"] is not None:
            rows.append(("Productivity", round(min(100, rec["productivity"]))))
        if rec["logged"]:
            rows.append(("With Activity", round(rec["logged"] / max(1, len(all_items)) * 100)))
        for lbl, pct in rows:
            self.metrics_box.addWidget(ProgressRow(lbl, pct))
        self.metrics_box.addStretch()
