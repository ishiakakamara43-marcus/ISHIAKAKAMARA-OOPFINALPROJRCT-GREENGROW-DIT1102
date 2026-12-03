"""Click-to-open detail views for every image card.

* ``ClickableFrame``      - a card (QFrame) that emits ``clicked`` (mouse or Enter/Space); child buttons such as
                            *Edit* keep working because they handle their own clicks.
* ``EntityDetailDialog``  - large picture + every field + related records for a Crop, Greenhouse or Field.
* ``ImageViewerDialog``   - large picture for banners, the sidebar picture and profile photos.

Pictures are scaled evenly (never stretched) at the screen's real pixel density, so they stay sharp.
"""
from __future__ import annotations

from datetime import date
from html import escape

from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QDialog,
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

from ..models import ClimateReading, Crop, Entity, Greenhouse, FarmField, Harvest, Task, Worker
from ..services import images as user_images
from ..services.i18n import tr
from .icons import FitImageLabel, card_photo, make_crop_artwork, make_person_photo_full, make_plot_artwork, person_avatar, person_photo
from .widgets import Panel, StatusBadge

_BODY_W = 640


# ----------------------------------------------------------------------------- clickable cards
class ClickableFrame(QFrame):
    """A card that can be clicked (or focused and activated with Enter / Space)."""

    clicked = pyqtSignal()

    def __init__(self, tip: str = "Click to view details", parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tr(tip))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            event.accept()       # accept the press, otherwise the release never reaches this card
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()   # last, because the slot may rebuild the page that owns this card

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)


class _ClickFilter(QObject):
    def __init__(self, widget: QWidget, callback):
        super().__init__(widget)
        self._cb = callback
        widget.installEventFilter(self)

    def eventFilter(self, obj, event):  # noqa: N802 (Qt API)
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            if obj.rect().contains(event.position().toPoint()):
                self._cb()
        return False


def make_clickable(widget: QWidget, callback, tip: str = "Click to view the full picture") -> None:
    """Make any widget (for example a picture label) open something when clicked."""
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setToolTip(tr(tip))
    widget._click_filter = _ClickFilter(widget, callback)   # keep a reference alive


# ----------------------------------------------------------------------------- helpers
def _screen_height(widget: QWidget) -> int:
    try:
        return widget.screen().availableGeometry().height()
    except Exception:
        return 800


def _picture_for(entity) -> QPixmap:
    kind = user_images.card_kind(type(entity))
    pm = card_photo(kind, user_images.card_key(entity), user_images.entity_slot(entity))
    if pm is not None and not pm.isNull():
        return pm
    if kind == "crop":
        return make_crop_artwork(entity.name, 960, 640)
    return make_plot_artwork(kind, 960, 640)


def _large_picture(pm: QPixmap, min_h: int = 200, max_h: int = 420) -> FitImageLabel:
    aspect = pm.width() / max(1, pm.height())
    return FitImageLabel(pm, max(0.8, min(2.4, aspect)), radius=12, min_h=min_h, max_h=max_h, max_upscale=1.5)


def _kv_grid(rows: list[tuple[str, str]]) -> QGridLayout:
    grid = QGridLayout()
    grid.setHorizontalSpacing(18)
    grid.setVerticalSpacing(7)
    grid.setColumnStretch(1, 1)
    for r, (k, v) in enumerate(rows):
        key = QLabel(tr(k))
        key.setStyleSheet("color: #647569; font-size: 8.5pt; background: transparent;")
        val = QLabel(v if v else "—")
        val.setWordWrap(True)
        val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        val.setStyleSheet("color: #142B1D; font-size: 9.5pt; font-weight: 700; background: transparent;")
        grid.addWidget(key, r, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(val, r, 1)
    return grid


def _lines_panel(title: str, icon: str, lines: list[str], empty: str) -> Panel:
    panel = Panel(tr(title), icon)
    if not lines:
        note = QLabel(tr(empty))
        note.setObjectName("muted")
        panel.body.addWidget(note)
    for text in lines:
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color: #364B3E; font-size: 9pt; background: transparent;")
        panel.body.addWidget(lbl)
    return panel


# ----------------------------------------------------------------------------- picture viewer
class ImageViewerDialog(QDialog):
    """Large view of one picture (banner, sidebar picture, profile photo)."""

    def __init__(self, title: str, pixmap: QPixmap, caption: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)
        head = QLabel(f"<b style='font-size:13pt;color:#14532D;'>{title}</b>")
        head.setStyleSheet("background: transparent;")
        lay.addWidget(head)
        pic = _large_picture(pixmap, min_h=140, max_h=520)
        pic.setMinimumWidth(_BODY_W)
        lay.addWidget(pic)
        if caption:
            cap = QLabel(caption)
            cap.setWordWrap(True)
            cap.setObjectName("muted")
            lay.addWidget(cap)
        row = QHBoxLayout()
        row.addStretch()
        close = QPushButton("Close")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        lay.addLayout(row)


# ----------------------------------------------------------------------------- record details
class EntityDetailDialog(QDialog):
    """Everything about one crop, greenhouse or field: large picture, all fields, related records."""

    def __init__(self, store, entity: Entity, current_user, settings=None, parent=None):
        super().__init__(parent)
        self.store, self.entity, self.user, self.settings = store, entity, current_user, settings
        self.edited = False
        self.cls = type(entity)
        singular = self.cls.TITLE[:-1] if self.cls.TITLE.endswith("s") else self.cls.TITLE
        self.setWindowTitle(f"{singular} details - {entity.summary()}")
        self.setModal(True)
        self.setMinimumWidth(_BODY_W + 70)
        self.resize(_BODY_W + 90, int(min(820, _screen_height(self) * 0.88)))

        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(18, 16, 18, 8)
        lay.setSpacing(12)

        lay.addWidget(_large_picture(_picture_for(entity)))
        lay.addLayout(self._header())

        info = Panel(tr("Details"), "leaf")
        info.body.addLayout(_kv_grid(self._field_rows()))
        lay.addWidget(info)

        if isinstance(entity, Crop):
            self._add_crop_sections(lay)
        else:
            self._add_plot_sections(lay)
        lay.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(body)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(18, 4, 18, 14)
        buttons.addStretch()
        if self.user.can("edit"):
            edit = QPushButton("Edit")
            edit.setObjectName("cardEditBtn")
            edit.setToolTip(tr("Edit this record and its picture"))
            edit.clicked.connect(self._edit)
            buttons.addWidget(edit)
        close = QPushButton("Close")
        close.setObjectName("primary")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(scroll, 1)
        outer.addLayout(buttons)

    # -- pieces
    def _money(self, amount: float, decimals: int = 2) -> str:
        if self.settings is not None:
            return self.settings.format_money(amount, decimals)
        return f"{amount:,.{decimals}f}"

    def _header(self) -> QHBoxLayout:
        e = self.entity
        row = QHBoxLayout()
        row.setSpacing(10)
        if isinstance(e, Crop):
            sub = escape(f"Variety: {e.variety or 'Standard'} · {e.location}")
            badges = [e.health, e.stage]
        else:
            sub = escape(f"{e.code} · {e.plot_type}")
            badges = [e.status]
        title = QLabel(f"<span style='font-size:16pt;font-weight:800;color:#142B1D;'>{escape(e.name)}</span><br>"
                       f"<span style='color:#647569;font-size:9pt;'>{sub}</span>")
        title.setStyleSheet("background: transparent;")
        row.addWidget(title, 1)
        for b in badges:
            row.addWidget(StatusBadge(b), 0, Qt.AlignmentFlag.AlignTop)
        return row

    def _field_rows(self) -> list[tuple[str, str]]:
        rows: list[tuple[str, str]] = []
        for spec in self.cls.visible_fields():
            value = getattr(self.entity, spec.name, None)
            if spec.kind == "ref":
                text = self.store.label(spec.ref, value)
            else:
                text = Entity.format_value(spec, value)
            rows.append((spec.label.split(" (")[0], text))
        if isinstance(self.entity, Crop):
            c = self.entity
            rows.append(("Progress", f"{c.progress_percent()}%"))
            rows.append(("Days to harvest", str(c.days_to_harvest())))
        else:
            rows.append(("Area (hectares)", f"{self.entity.area_sqm / 10000:.2f} ha"))
        return rows

    def _tasks_at(self, code: str) -> list[str]:
        code = (code or "").strip().upper()
        tasks = [t for t in self.store.repo(Task).all()
                 if (t.location or "").strip().upper() == code and t.status != "Done"]
        tasks.sort(key=lambda t: t.due_date)
        return [escape(f"{t.title} · {t.category} · due {t.due_date:%d %b %Y} · {t.status}") for t in tasks[:6]]

    def _plot_for(self, code: str):
        code = (code or "").strip().upper()
        for cls in (Greenhouse, FarmField):
            for p in self.store.repo(cls).all():
                if p.code.strip().upper() == code:
                    return p
        return None

    def _add_crop_sections(self, lay: QVBoxLayout) -> None:
        c = self.entity
        grow = Panel(tr("Growth"), "clock")
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(c.progress_percent())
        bar.setTextVisible(False)
        grow.body.addWidget(bar)
        txt = QLabel(f"<b>{c.progress_percent()}%</b> complete · {c.days_to_harvest()} day(s) to harvest · "
                     f"planted {c.planted_on:%d %b %Y} · harvest {c.expected_harvest:%d %b %Y}")
        txt.setWordWrap(True)
        txt.setStyleSheet("background: transparent; font-size: 9pt; color: #364B3E;")
        grow.body.addWidget(txt)
        lay.addWidget(grow)

        plot = self._plot_for(c.location)
        if plot is not None:
            lay.addWidget(_lines_panel(
                "Grown in", "greenhouse",
                [escape(f"{plot.name} ({plot.code}) · {plot.plot_type} · {plot.area_sqm:,.0f} m² · {plot.status}")], ""))

        harvests = sorted((h for h in self.store.repo(Harvest).all() if h.crop_id == c.id),
                          key=lambda h: h.harvested_on, reverse=True)
        lines = []
        if harvests:
            total_kg = sum(h.quantity_kg for h in harvests)
            total_rev = sum(h.revenue for h in harvests)
            lines.append(f"<b>{len(harvests)}</b> harvest(s) · <b>{total_kg:,.0f} kg</b> · "
                         f"<b>{self._money(total_rev)}</b> revenue")
            lines += [f"{h.harvested_on:%d %b %Y} · {h.quantity_kg:,.0f} kg · grade {h.grade} · "
                      f"{self._money(h.revenue)}" for h in harvests[:5]]
        lay.addWidget(_lines_panel("Harvests", "harvest", lines, "No harvests recorded for this crop yet."))
        lay.addWidget(_lines_panel("Open tasks at this location", "check", self._tasks_at(c.location),
                                   "No open tasks at this location."))

    def _add_plot_sections(self, lay: QVBoxLayout) -> None:
        p = self.entity
        code = p.code.strip().upper()
        crops = [c for c in self.store.repo(Crop).all() if (c.location or "").strip().upper() == code]
        lay.addWidget(_lines_panel(
            "Crops growing here", "crop",
            [f"<b>{escape(c.name)}</b> ({escape(c.variety or 'Standard')}) · {c.stage} · {c.health} · "
             f"{c.progress_percent()}% · harvest {c.expected_harvest:%d %b %Y}" for c in crops],
            "No crops are planted here at the moment."))

        if isinstance(p, Greenhouse):
            readings = sorted((r for r in self.store.repo(ClimateReading).all() if r.greenhouse_id == p.id),
                              key=lambda r: r.recorded_at, reverse=True)
            if readings:
                r = readings[0]
                panel = Panel(tr("Latest climate reading"), "leaf")
                panel.body.addLayout(_kv_grid([
                    ("Recorded at", f"{r.recorded_at:%d %b %Y %H:%M}"),
                    ("Temperature (C)", f"{r.temperature_c:.1f}"),
                    ("Humidity (%)", f"{r.humidity_pct:.0f}"),
                    ("CO2 (ppm)", f"{r.co2_ppm:,.0f}"),
                    ("Light (lux)", f"{r.light_lux:,.0f}"),
                    ("Soil moisture (%)", f"{r.soil_moisture_pct:.0f}"),
                    ("pH", f"{r.ph:.1f}"),
                    ("EC (mS/cm)", f"{r.ec_ms_cm:.2f}"),
                ]))
                lay.addWidget(panel)
            else:
                lay.addWidget(_lines_panel("Latest climate reading", "leaf", [], "No climate readings yet."))
        lay.addWidget(_lines_panel("Open tasks at this location", "check", self._tasks_at(p.code),
                                   "No open tasks at this location."))

    def _edit(self) -> None:
        from .dialogs import save_entity   # imported here: dialogs.py imports this package's icons
        if save_entity(self, self.store, self.cls, self.entity):
            self.edited = True
            self.accept()


# ----------------------------------------------------------------------------- worker / farmer profile
class PersonProfileDialog(QDialog):
    """Individual profile of a Worker or Farmer: large round picture, every field and (for workers) open tasks."""

    PICTURE = 140          # initials avatar size (shown only when there is no picture)
    PHOTO_MAX = (240, 240)  # the uploaded picture is shown whole inside a circle of this size

    def __init__(self, store, person: Entity, current_user, settings=None, parent=None):
        super().__init__(parent)
        self.store, self.person, self.user, self.settings = store, person, current_user, settings
        self.edited = False
        self.cls = type(person)
        singular = self.cls.TITLE[:-1] if self.cls.TITLE.endswith("s") else self.cls.TITLE
        self.setWindowTitle(f"{singular} profile - {person.full_name}")
        self.setModal(True)
        self.setMinimumWidth(520)

        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(18, 16, 18, 8)
        lay.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(16)
        self.pic = QLabel()
        self.pic.setStyleSheet("background: transparent;")
        photo = person_photo(person)
        if photo is not None:                                  # whole picture, never cropped
            pm = make_person_photo_full(photo, *self.PHOTO_MAX)
            self.pic.setPixmap(pm)
            self.pic.setFixedSize(int(pm.width() / pm.devicePixelRatio()), int(pm.height() / pm.devicePixelRatio()))
        else:
            self.pic.setFixedSize(self.PICTURE, self.PICTURE)
            self.pic.setPixmap(person_avatar(person, self.PICTURE))
        head.addWidget(self.pic, 0, Qt.AlignmentFlag.AlignTop)
        title = QLabel(f"<span style='font-size:16pt;font-weight:800;color:#142B1D;'>{escape(person.full_name)}</span><br>"
                       f"<span style='color:#647569;font-size:9pt;'>{escape(person.role)}</span>")
        title.setStyleSheet("background: transparent;")
        head.addWidget(title, 1, Qt.AlignmentFlag.AlignVCenter)
        if isinstance(person, Worker):
            head.addWidget(StatusBadge(person.status), 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(head)

        info = Panel(tr("Details"), "leaf")
        info.body.addLayout(_kv_grid(self._field_rows()))
        lay.addWidget(info)

        lay.addWidget(self._performance_panel())

        if isinstance(person, Worker):
            mine = [t for t in self.store.repo(Task).all() if t.worker_id == person.id]
            done = sum(1 for t in mine if t.status == "Done")
            overdue = sum(1 for t in mine if t.status != "Done" and t.due_date < date.today())
            lay.addWidget(_lines_panel(
                "Task summary", "task",
                [f"<b>{len(mine)}</b> task(s) assigned · <b>{done}</b> completed · "
                 f"<b>{len(mine) - done}</b> open · <b>{overdue}</b> overdue"], ""))
            tasks = sorted((t for t in mine if t.status != "Done"), key=lambda t: t.due_date)
            lay.addWidget(_lines_panel(
                "Open tasks", "check",
                [escape(f"{t.title} · {t.category} · due {t.due_date:%d %b %Y} · {t.status}") for t in tasks[:6]],
                "No open tasks assigned."))
        lay.addStretch()

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(body)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(18, 4, 18, 14)
        buttons.addStretch()
        perf = QPushButton("Performance & reports")
        perf.setToolTip(tr("Daily performance, activities, attendance and PDF / Excel reports for this person"))
        perf.clicked.connect(self._open_performance)
        buttons.addWidget(perf)
        if self.user.can("edit"):
            edit = QPushButton("Edit / change picture")
            edit.setObjectName("cardEditBtn")
            edit.setToolTip(tr("Edit this record and its profile picture"))
            edit.clicked.connect(self._edit)
            buttons.addWidget(edit)
        close = QPushButton("Close")
        close.setObjectName("primary")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(scroll, 1)
        outer.addLayout(buttons)
        self.resize(560, int(min(640, _screen_height(self) * 0.85)))

    def _performance_panel(self) -> Panel:
        """Last 30 days of recorded attendance, activities and productivity for this person."""
        from ..models import ActivityLog, AttendanceRecord
        from ..services import people_reports as pr
        kind = "worker" if isinstance(self.person, Worker) else "farmer"
        start, end = pr.default_period(30)
        s = pr.summarize(kind, self.person.id, self.store.repo(AttendanceRecord).all(),
                         self.store.repo(ActivityLog).all(), self.store.repo(Task).all(), start, end)
        if not s.days_recorded and not s.activities:
            return _lines_panel("Performance (last 30 days)", "trend", [],
                                "No attendance or activities recorded yet. Use Performance & reports to add them.")
        lines = [f"Attendance <b>{pr.fmt_pct(s.attendance_pct)}</b> · <b>{s.present + s.late + s.half_day}</b> day(s) worked · "
                 f"<b>{s.absent}</b> absent · <b>{s.on_leave}</b> on leave",
                 f"<b>{pr.fmt_num(s.hours, 1)}</b> hours · <b>{s.activities}</b> activit{'y' if s.activities == 1 else 'ies'} · "
                 f"productivity <b>{pr.fmt_pct(s.productivity)}</b> · rating <b>{pr.rating_label(s.rating)}</b>",
                 f"Overall performance score <b>{pr.fmt_pct(s.score)}</b>"]
        return _lines_panel("Performance (last 30 days)", "trend", lines, "")

    def _open_performance(self) -> None:
        from .people_performance import PerformanceDialog   # imported here: that module imports the form dialogs
        dlg = PerformanceDialog(self.store, self.person, self.user, self.settings, self)
        dlg.exec()
        if dlg.edited:
            self.edited = True
            self.accept()

    def _field_rows(self) -> list[tuple[str, str]]:
        rows = []
        for spec in self.cls.visible_fields():
            value = getattr(self.person, spec.name, None)
            text = self.store.label(spec.ref, value) if spec.kind == "ref" else Entity.format_value(spec, value)
            if spec.name == "daily_wage" and self.settings is not None:
                text = self.settings.format_money(value or 0, 2)
            rows.append((spec.label.split(" (")[0], text))
        return rows

    def _edit(self) -> None:
        from .dialogs import save_entity
        if save_entity(self, self.store, self.cls, self.person):
            self.edited = True
            self.accept()
