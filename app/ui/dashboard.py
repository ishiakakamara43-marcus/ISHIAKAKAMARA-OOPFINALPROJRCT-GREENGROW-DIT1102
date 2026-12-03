"""Restyled Dashboard page matching GreenGrow Reference Image 14."""
from __future__ import annotations
from datetime import date
import math
import os
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..models import ClimateReading, Crop, Expense, FarmField, Greenhouse, Harvest, InventoryItem, Task, Worker
from ..services.reports import ReportBuilder
from .charts import ArcGauge, BarChart, LineChart
from ..services import images as user_images
from .detail_view import ClickableFrame, EntityDetailDialog
from .icons import BANNER_COMPACT_HEIGHT, set_banner_height, ScenicBanner, make_crop_artwork, make_icon, make_pixmap, load_crop_image, photo_card_label
from .widgets import Panel, StatCard, StatusBadge, icon_badge


# (icon colour, badge background) per activity type
ACTIVITY_COLORS = {
    "harvest": ("#D97706", "#FEF3E2"),
    "finance": ("#2563EB", "#E3EEFC"),
    "crop": ("#169B46", "#E6F6EB"),
    "check": ("#169B46", "#E6F6EB"),
}


class _FitBody(QWidget):
    """Dashboard body that never demands more width than the window offers.

    The scroll area normally widens its content to the layout's minimum width, which
    pushed the right-hand cards off-screen (horizontal scrolling is disabled). Reporting
    no minimum width keeps the whole dashboard inside the viewport instead.
    """

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        return QSize(0, hint.height())


# Responsive tiers (vector fonts + spacing only; nothing is scaled, so text/images stay sharp).
# (max viewport width, page margin, spacing, panel margin, KPI value pt, KPI title pt, KPI sub pt,
#  panel title pt, small text pt, KPI inner margin)
_TIERS = (
    (1010, 6, 5, 8, 10.5, 7.0, 6.5, 9.0, 7.5, 4),
    (1130, 8, 6, 10, 11.5, 7.5, 7.0, 9.5, 8.0, 5),
    (1260, 10, 7, 12, 12.5, 8.0, 7.0, 10.0, 8.0, 6),
)


class _EnvGauge(ArcGauge):
    """Dashboard gauge. The shared ArcGauge now lays itself out from the widget size, so this
    subclass only keeps the name used by the Dashboard."""


class _EnvLineChart(LineChart):
    """Dashboard trend chart. The shared LineChart now thins its own x labels and picks round axis
    numbers from the widget size, so this subclass only keeps the name used by the Dashboard."""


class Dashboard(QScrollArea):
    navigate_to = pyqtSignal(str)
    data_changed = pyqtSignal()   # a record was edited from a detail window

    def __init__(self, store, settings_service, current_user, open_dialog, parent=None):
        super().__init__(parent)
        self.store = store
        self.settings = settings_service
        self.current_user = current_user
        self.open_dialog = open_dialog

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        body = _FitBody()
        body.setObjectName("page")
        self.setWidget(body)
        self._tier = None
        self._panels: list[Panel] = []

        root = QVBoxLayout(body)
        self._root = root
        root.setContentsMargins(14, 8, 14, 10)
        root.setSpacing(8)

        # ---- Scenic Header Banner (uses assets/images/dashboard_banner.jpg) ----
        self.banner = ScenicBanner(
            "Dashboard",
            "Welcome back! Here is your farm at a glance",
            "Grow Smarter,\nFarm Better!",
            "dashboard",
        )
        set_banner_height(self.banner, BANNER_COMPACT_HEIGHT, BANNER_COMPACT_HEIGHT)   # same height as the Settings banner
        root.addWidget(self.banner)

        # ---- 7 KPI Stat Cards Row ----
        kpi_row = QHBoxLayout()
        self._kpi_row = kpi_row
        kpi_row.setSpacing(8)
        self.stats: dict[str, StatCard] = {}
        kpi_specs = [
            ("gh", "Greenhouses", "green", "greenhouse"),
            ("fields", "Total Fields", "peach", "field"),
            ("crops", "Crops Growing", "mint", "crop"),
            ("tasks", "Today's Tasks", "blue", "task"),
            ("exp", "Expenses", "pink", "receipt"),
            ("rev", "Revenue", "lime", "trend"),
            ("profit", "Net Profit", "emerald", "finance"),
        ]
        for key, label, tone, ic in kpi_specs:
            card = StatCard(label, "0", "", tone, ic, compact=True)
            self.stats[key] = card
            kpi_row.addWidget(card, 1)
        root.addLayout(kpi_row)

        # ---- Middle Row: Crop Health (3x2) | Environmental Conditions | Quick Actions ----
        mid = QHBoxLayout()
        self._mid = mid
        mid.setSpacing(8)

        self.health_panel = Panel("Crop Health Overview", "crop", "View All →")
        self.health_panel.action_clicked.connect(lambda: self.navigate_to.emit("Crops & Varieties"))
        mid.addWidget(self.health_panel, 4)

        self.env_panel = Panel("Environmental Conditions", "climate")
        live_pill = StatusBadge("● Live Data", "green")
        self.env_panel.header_layout.addWidget(live_pill)
        mid.addWidget(self.env_panel, 4)

        quick_panel = Panel("Quick Actions", "task")
        qgrid = QGridLayout()
        qgrid.setSpacing(6)
        can_create = self.current_user.can("create")
        quick_specs = [
            ("Add Crop", Crop, "mint", "crop"),
            ("New Task", Task, "mint", "task"),
            ("Harvest", Harvest, "peach", "harvest"),
            ("Expense", Expense, "blue", "finance"),
            ("Worker", Worker, "purple", "worker"),
            ("Climate", ClimateReading, "teal", "climate"),
        ]
        for idx, (text, cls, tone, ic) in enumerate(quick_specs):
            btn = QPushButton(f" {text}")
            btn.setObjectName("quickTile")
            btn.setProperty("tone", tone)
            btn.setIcon(make_icon(ic, 16, "#14532D"))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setMinimumHeight(38)
            btn.setStyleSheet("padding: 8px 6px; font-size: 8.5pt;")
            btn.setEnabled(can_create)
            if not can_create:
                btn.setToolTip(f"Role '{self.current_user.user_role}' has read-only access")
            btn.clicked.connect(lambda _=False, c=cls: self.open_dialog(c))
            qgrid.addWidget(btn, idx // 2, idx % 2)
        quick_panel.body.addLayout(qgrid)
        quick_panel.body.addStretch()
        mid.addWidget(quick_panel, 2)
        root.addLayout(mid, 5)

        # ---- Bottom Row: Upcoming Tasks | Farm Productivity | Recent Activities ----
        bot = QHBoxLayout()
        self._bot = bot
        bot.setSpacing(8)

        self.tasks_panel = Panel("Upcoming Tasks", "task", "View All →")
        self.tasks_panel.action_clicked.connect(lambda: self.navigate_to.emit("Tasks"))
        bot.addWidget(self.tasks_panel, 3)

        prod_panel = Panel("Farm Productivity", "reports")
        self.bars = BarChart(unit="kg")
        self.bars.setMinimumHeight(90)
        prod_panel.body.addWidget(self.bars)
        bot.addWidget(prod_panel, 4)

        self.act_panel = Panel("Recent Activities", "clock", "View All →")
        self.act_panel.action_clicked.connect(lambda: self.navigate_to.emit("Reports & Analytics"))
        bot.addWidget(self.act_panel, 3)
        root.addLayout(bot, 4)

        self._panels = [self.health_panel, self.env_panel, quick_panel, self.tasks_panel, prod_panel, self.act_panel]
        self._quick_buttons = quick_panel.findChildren(QPushButton)
        self.refresh()

    # ---- Responsive fit -------------------------------------------------------
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_tier(self.viewport().width())

    def _apply_tier(self, width: int) -> None:
        tier = next((t for t in _TIERS if width <= t[0]), None)
        if tier == self._tier and self._tier is not None:
            return
        if tier is None and self._tier is None and getattr(self, "_tier_set", False):
            return
        self._tier, self._tier_set = tier, True
        if tier is None:   # roomy window: original look
            margin, gap, pm, val, ttl, sub, ptitle, small, km = 14, 8, 14, 13.5, 8.5, 7.5, 11.0, 8.5, 8
            css = ""
        else:
            _, margin, gap, pm, val, ttl, sub, ptitle, small, km = tier
            css = (
                f"QLabel#statValueCompact {{ font-size: {val}pt; }}"
                f"QLabel#statTitle {{ font-size: {ttl}pt; }}"
                f"QLabel#statSub {{ font-size: {sub}pt; }}"
                f"QLabel#panelTitle {{ font-size: {ptitle}pt; }}"
                f"QPushButton#linkBtn {{ font-size: {small}pt; padding: 2px 2px; }}"
                f"QLabel#badge {{ padding: 2px 5px; }}"
            )
        self.setStyleSheet(css)
        self._root.setContentsMargins(margin, 8, margin, 10)
        self._root.setSpacing(gap)
        for lay in (self._kpi_row, self._mid, self._bot):
            lay.setSpacing(gap)
        for panel in self._panels:
            panel.body.setContentsMargins(pm, 12 if pm > 10 else 8, pm, 12 if pm > 10 else 8)
        for card in self.stats.values():
            card.layout().setContentsMargins(km, 8, km, 8)
        for btn in getattr(self, "_quick_buttons", []):
            btn.setStyleSheet(f"padding: 8px {6 if tier is None else 3}px; font-size: {8.5 if tier is None or tier[0] > 1130 else 8}pt;")

    def _show_details(self, crop) -> None:
        dlg = EntityDetailDialog(self.store, crop, self.current_user, self.settings, self)
        dlg.exec()
        if dlg.edited:
            self.data_changed.emit()

    def refresh(self) -> None:
        s = self.store
        crops = s.repo(Crop).all()
        tasks = s.repo(Task).all()
        gh = s.repo(Greenhouse).all()
        fields = s.repo(FarmField).all()
        harvests = s.repo(Harvest).all()
        expenses = s.repo(Expense).all()
        inventory = s.repo(InventoryItem).all()
        rb = ReportBuilder(crops, harvests, expenses, tasks, inventory)
        money = self.settings.format_money

        today_tasks = [t for t in tasks if t.due_date == date.today()]
        pending = sum(t.status != "Done" for t in today_tasks)

        self.stats["gh"].set_values(str(len(gh)), f"↑ {sum(g.status == 'Active' for g in gh)} active")
        self.stats["fields"].set_values(str(len(fields)), f"↑ {sum(f.status == 'Active' for f in fields)} active")
        self.stats["crops"].set_values(str(len(crops)), f"↑ {len({c.name for c in crops})} types")
        self.stats["tasks"].set_values(str(len(today_tasks) or len(tasks)), f"{pending} pending today")
        self.stats["exp"].set_values(money(rb.total_expenses()), f"{len(expenses)} expenses")
        self.stats["rev"].set_values(money(rb.total_revenue()), f"{rb.total_production_kg():,.0f} kg sold")
        self.stats["profit"].set_values(money(rb.net_profit()), f"{rb.profit_margin():.1f}% margin")

        # ---- Crop Health 3x2 Cards ----
        self.health_panel.clear_content()
        if crops:
            grid = QGridLayout()
            grid.setSpacing(8)
            for idx, crop in enumerate(sorted(crops, key=lambda c: c.expected_harvest)[:6]):
                card = ClickableFrame()
                card.setObjectName("subcard")
                card.clicked.connect(lambda obj=crop: self._show_details(obj))
                cl = QVBoxLayout(card)
                cl.setContentsMargins(6, 6, 6, 6)
                cl.setSpacing(3)

                art = photo_card_label("crop", crop.name, 42, 118, slot=user_images.entity_slot(crop))
                cl.addWidget(art)

                top = QHBoxLayout()
                nm = QLabel(f"<b>{crop.name}</b><br><span style='color:#647569;font-size:8pt;'>{crop.location}</span>")
                nm.setStyleSheet("background: transparent;")
                top.addWidget(nm, 1)
                top.addWidget(StatusBadge(crop.health), 0, Qt.AlignmentFlag.AlignTop)
                cl.addLayout(top)

                prow = QHBoxLayout()
                bar = QProgressBar()
                bar.setRange(0, 100)
                pct = crop.progress_percent()
                bar.setValue(pct)
                bar.setTextVisible(False)
                pct_lbl = QLabel(f"{pct}%")
                pct_lbl.setStyleSheet("font-size:8pt;font-weight:700;color:#14532D;background:transparent;")
                prow.addWidget(bar, 1)
                prow.addWidget(pct_lbl)
                cl.addLayout(prow)

                grid.addWidget(card, idx // 3, idx % 3)
            self.health_panel.body.addLayout(grid)
        else:
            self.health_panel.body.addWidget(QLabel("No crops yet — use Quick Actions to add one."))
        self.health_panel.body.addStretch()

        # ---- Environmental Conditions: 3 ArcGauges + 3 mini tiles + 24h LineChart ----
        self.env_panel.clear_content()
        readings = sorted(s.repo(ClimateReading).all(), key=lambda r: r.recorded_at)
        if readings:
            last = readings[-1]
            series_src = [r for r in readings if r.greenhouse_id == last.greenhouse_id][-12:]

            gauges = QHBoxLayout()
            gauges.setSpacing(6)
            gauges.addWidget(_EnvGauge("Temperature", last.temperature_c, 0, 50, "°C", "#EF4444"), 1)
            gauges.addWidget(_EnvGauge("Humidity", last.humidity_pct, 0, 100, "%", "#2D8CF0"), 1)
            gauges.addWidget(_EnvGauge("CO₂", last.co2_ppm, 0, 1200, " ppm", "#18B24E"), 1)
            for _i in range(gauges.count()):
                gauges.itemAt(_i).widget().setMinimumSize(78, 96)
            self.env_panel.body.addLayout(gauges)

            mini_row = QHBoxLayout()
            mini_row.setSpacing(8)
            for lbl, val, bg, ic, ic_col in (
                ("Soil Moisture", f"{last.soil_moisture_pct:.0f}%", "#FEF3E2", "droplet", "#D97706"),
                ("pH Level", f"{last.ph:.1f}", "#E5F6EC", "flask", "#169B46"),
                ("Light", f"{last.light_lux:,.0f} lux", "#FEF7D6", "sun", "#EAB308"),
            ):
                tile = QFrame()
                tile.setStyleSheet(f"QFrame {{ background: {bg}; border-radius: 10px; border: none; }}")
                tile.setMinimumHeight(48)
                tl = QHBoxLayout(tile)
                tl.setContentsMargins(6, 6, 6, 6)
                tl.setSpacing(6)
                t_ic = QLabel()
                t_ic.setPixmap(make_pixmap(ic, 20, ic_col))
                t_ic.setFixedSize(24, 24)
                t_ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
                t_ic.setStyleSheet("background: transparent;")
                t_col = QVBoxLayout()
                t_col.setSpacing(0)
                t_lbl = QLabel(lbl)
                t_lbl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                t_lbl.setStyleSheet("background: transparent; font-size: 8pt; color: #4E6054;")
                t_val = QLabel(val)
                t_val.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                t_val.setStyleSheet("background: transparent; font-size: 10pt; font-weight: 700; color: #14261B;")
                t_col.addWidget(t_lbl)
                t_col.addWidget(t_val)
                # icon + text block centred together inside the tile
                tl.addStretch(1)
                tl.addWidget(t_ic, 0, Qt.AlignmentFlag.AlignVCenter)
                tl.addLayout(t_col)
                tl.addStretch(1)
                mini_row.addWidget(tile, 1)
            self.env_panel.body.addLayout(mini_row)

            chart = _EnvLineChart()
            chart.setMinimumHeight(125)
            xlabels = [r.recorded_at.strftime("%H:%M") for r in series_src]   # chart thins them to fit
            chart.set_series(
                [
                    ("Temperature (°C)", "#F59E0B", [r.temperature_c for r in series_src]),
                    ("Humidity (%)", "#2D8CF0", [r.humidity_pct for r in series_src]),
                ],
                xlabels=xlabels,
            )
            self.env_panel.body.addWidget(chart)
        else:
            self.env_panel.body.addWidget(QLabel("No climate readings yet — click 'Log Climate' to add one."))

        # ---- Upcoming Tasks ----
        self.tasks_panel.clear_content()
        upcoming = sorted([t for t in tasks if t.status != "Done"], key=lambda t: t.due_date)[:4]
        for t in upcoming:
            row = QHBoxLayout()
            overdue = t.due_date < date.today()
            ic = (icon_badge("alert", "#DC2626", "#FDE8E8") if overdue
                  else icon_badge("task", "#169B46", "#E6F6EB"))
            when = "Today" if t.due_date == date.today() else f"{t.due_date:%d %b}"
            txt = QLabel(f"<b>{t.title}</b><br><span style='color:#647569;font-size:8pt;'>{when} · {t.location}</span>")
            txt.setStyleSheet("background: transparent;")
            variant = "red" if t.due_date <= date.today() else ("blue" if t.status == "Scheduled" else "amber")
            badge = StatusBadge("High" if t.due_date < date.today() else t.status, variant)
            row.addWidget(ic)
            row.addWidget(txt, 1)
            row.addWidget(badge)
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(row)
            self.tasks_panel.body.addWidget(wrap)
        if not upcoming:
            self.tasks_panel.body.addWidget(QLabel("All tasks completed!"))
        self.tasks_panel.body.addStretch()

        # ---- Productivity Bar Chart ----
        self.bars.set_data(list(rb.yield_by_crop().items())[:5], unit="kg")

        # ---- Recent Activities ----
        self.act_panel.clear_content()
        events = []
        for h in harvests:
            crop = s.repo(Crop).get(h.crop_id)
            events.append((h.harvested_on, "harvest", f"Harvest recorded – {h.quantity_kg:,.0f} kg ({crop.name if crop else 'Crop'})"))
        for e in expenses:
            events.append((e.spent_on, "finance", f"Expense recorded – {e.description}"))
        for c in crops:
            events.append((c.planted_on, "crop", f"Crop planted – {c.name} ({c.location})"))
        for t in tasks:
            if t.status == "Done":
                events.append((t.due_date, "check", f"Task completed – {t.title}"))
        for when, ic_name, text in sorted(events, key=lambda item: item[0], reverse=True)[:4]:
            ago = (date.today() - when).days
            ago_txt = "Today" if ago <= 0 else f"{ago}d ago"
            row = QHBoxLayout()
            ic_col, ic_bg = ACTIVITY_COLORS.get(ic_name, ("#169B46", "#E6F6EB"))
            ic = icon_badge(ic_name, ic_col, ic_bg)
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("background: transparent; font-size: 8.5pt;")
            tm = QLabel(ago_txt)
            tm.setObjectName("muted")
            row.addWidget(ic)
            row.addWidget(lbl, 1)
            row.addWidget(tm)
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(row)
            self.act_panel.body.addWidget(wrap)
        self.act_panel.body.addStretch()
