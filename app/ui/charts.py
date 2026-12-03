"""Custom-painted PyQt6 charts for GreenGrow.

Zero dependencies beyond PyQt6. Every chart keeps the same public API as before
(set_data / set_series / set_reading), so all pages work unchanged.

- ArcGauge        : sensor gauge with end-knob, auto-fitting value text (Dashboard, Climate, Fields)
- DonutChart      : segmented ring, centre metric, legend with exact percentages (always sum to 100%)
- BarChart        : single-series rounded-top bars with value labels
- GroupedBarChart : multi-series bars (Finance, Reports, Crops...) with zero baseline, optional trend line
- LineChart       : smooth curves with soft area fill, hover read-out

Shared design rules
- "Nice" axis scales (0 / 250 / 500 ...) computed in chart_math, so gridlines are round numbers
- Everything is laid out from measured text (QFontMetrics) at whatever size the widget has:
  value labels try the full figure, then a compact one (1.2k), and are left out (still in the hover
  read-out) rather than ever overlapping; legends wrap onto a second row; x labels are thinned;
  names are elided; the donut legend adapts to the space it gets
- All lines/edges are snapped to the *device* pixel grid, so text and strokes stay crisp on any screen scale
- Hover any bar / slice / point for the exact figures (tooltips are built only when needed)
- Charts glide in when their data changes (cheap: only the chart area repaints, only while visible)
"""
from __future__ import annotations

import html
import math

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QToolTip, QWidget

from .chart_math import (
    flow_rows,
    fmt_bar,
    fmt_compact,
    fmt_tick,
    fmt_value,
    label_step,
    nice_scale,
    percentages,
    tick_step,
)

PALETTE = ["#18B24E", "#2D8CF0", "#F59E0B", "#8B5CF6", "#EF4444", "#14B8A6"]

INK = QColor("#14261B")          # primary text
INK_2 = QColor("#2F4537")        # secondary text
MUTED = QColor("#647569")        # captions, empty states
AXIS = QColor("#788A7E")         # axis numbers
GRID = QColor("#E6EEE8")         # grid lines
BASELINE = QColor("#A9BDB0")     # zero line
FAMILY = ["Segoe UI", "Inter", "Helvetica Neue", "Arial"]

INTRO_MS = 520


def _font(pt: float, weight=QFont.Weight.Normal) -> QFont:
    f = QFont()
    f.setFamilies(FAMILY)
    f.setPointSizeF(max(5.5, pt))
    f.setWeight(weight)
    return f


def _elide(fm: QFontMetrics, text: str, width: float) -> str:
    return fm.elidedText(str(text), Qt.TextElideMode.ElideRight, max(8, int(width)))


def _rgba(color: str, alpha: int) -> QColor:
    c = QColor(color)
    c.setAlpha(alpha)
    return c


def _bar_path(x: float, y: float, w: float, h: float, r: float, up: bool = True) -> QPainterPath:
    """Rectangle with only the outer (free) end rounded: top for positive bars, bottom for negative."""
    r = max(0.0, min(r, w / 2, h))
    path = QPainterPath()
    if h <= 0 or w <= 0:
        return path
    if up:
        path.moveTo(x, y + h)
        path.lineTo(x, y + r)
        path.quadTo(x, y, x + r, y)
        path.lineTo(x + w - r, y)
        path.quadTo(x + w, y, x + w, y + r)
        path.lineTo(x + w, y + h)
    else:
        path.moveTo(x, y)
        path.lineTo(x, y + h - r)
        path.quadTo(x, y + h, x + r, y + h)
        path.lineTo(x + w - r, y + h)
        path.quadTo(x + w, y + h, x + w, y + h - r)
        path.lineTo(x + w, y)
    path.closeSubpath()
    return path


def _pick(fm: QFontMetrics, candidates: list[str], max_w: float) -> str | None:
    """First candidate text that fits in max_w pixels, else None (label is skipped, never overlapped)."""
    for text in candidates:
        if fm.horizontalAdvance(text) + 2 <= max_w:
            return text
    return None


class _ChartBase(QWidget):
    """Mouse tracking, lazy hover tooltips, pixel snapping and the data-change glide shared by all charts.

    Subclasses fill self._hits while painting: (area, tooltip text or a function returning it, hover id).
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._hits: list[tuple[QRectF, object, int]] = []
        self._hover: int | None = None
        self._tip_id: int | None = None
        self._t = 1.0                       # glide progress 0..1 (1 = fully drawn)
        self._sig = None                    # signature of the data currently shown
        self._pending_intro = False
        self._intro = QVariantAnimation(self)
        self._intro.setStartValue(0.0)
        self._intro.setEndValue(1.0)
        self._intro.setDuration(INTRO_MS)
        self._intro.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._intro.valueChanged.connect(self._on_intro)
        self._intro.finished.connect(self._on_intro_done)

    # ---- glide-in when data changes ----------------------------------------------------------
    def _data_changed(self, signature) -> None:
        """Call from set_* with something comparable describing the data. Replays the glide only on real changes."""
        if signature == self._sig:
            return
        first = self._sig is None
        self._sig = signature
        if first and not self.isVisible():
            self._t = 1.0
            self._pending_intro = True      # play once, when the chart first becomes visible
        elif self.isVisible():
            self._start_intro()
        else:
            self._pending_intro = True
        self.update()

    def _start_intro(self) -> None:
        self._pending_intro = False
        self._intro.stop()
        self._t = 0.0
        self._intro.start()

    def _on_intro(self, v) -> None:
        self._t = float(v)
        self.update()

    def _on_intro_done(self) -> None:
        self._t = 1.0
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._pending_intro and self.width() > 20:
            self._start_intro()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        if self._intro.state() == QVariantAnimation.State.Running:
            self._intro.stop()
        self._t = 1.0

    # ---- helpers -----------------------------------------------------------------------------
    def _snap(self, v: float) -> float:
        """Centre a 1px line on a *device* pixel so it is drawn sharp on any display scale."""
        d = self.devicePixelRatioF() or 1.0
        return (math.floor(v * d) + 0.5) / d

    def _scale(self) -> float:
        """Slightly smaller type in very small charts (never below 88%) so everything keeps fitting."""
        w, h = self.width(), self.height()
        return 0.9 if (h < 150 or w < 240) else 1.0

    def _begin(self) -> QPainter:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        self._hits = []
        return p

    def _empty(self, p: QPainter, text: str) -> None:
        p.setPen(MUTED)
        p.setFont(_font(9))
        fm = QFontMetrics(p.font())
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, _elide(fm, text, self.width() - 8))
        p.end()

    def _legend_plan(self, names: list[str], fm: QFontMetrics, chip_w: float, avail: float, max_rows: int = 2):
        """Pack legend chips into rows; returns (rows, per-item text widths, row height)."""
        avail = max(40.0, avail)
        widths = [min(fm.horizontalAdvance(n), avail - chip_w - 4) for n in names]
        rows = flow_rows([chip_w + wd for wd in widths], avail, 18.0, max_rows)
        return rows, widths, fm.height() + 4

    def _hit_at(self, pos: QPointF):
        for rect, tip, hid in reversed(self._hits):
            if rect.contains(pos):
                return (tip() if callable(tip) else tip), hid
        return None, None

    def mouseMoveEvent(self, event) -> None:
        tip, hid = self._hit_at(event.position())
        if hid != self._hover:
            self._hover = hid
            self.update()
        # Only touch the tooltip when the hovered item changes: re-showing it on every pixel flickers
        if hid != self._tip_id:
            self._tip_id = hid
            if tip:
                QToolTip.showText(event.globalPosition().toPoint(), tip, self)
            else:
                QToolTip.hideText()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hover is not None:
            self._hover = None
            self.update()
        self._tip_id = None
        QToolTip.hideText()
        super().leaveEvent(event)


# --------------------------------------------------------------------------------------------------
class ArcGauge(_ChartBase):
    """Gauge with a rounded progress arc and a knob at the current value."""

    def __init__(
        self,
        title: str,
        value: float = 0.0,
        min_val: float = 0.0,
        max_val: float = 100.0,
        unit: str = "",
        color: str = "#18B24E",
        range_label: str = "",
        parent=None,
    ):
        super().__init__(parent)
        self._title = title
        self._value = value
        self._min = min_val
        self._max = max_val
        self._unit = unit
        self._color = color
        self._range_label = range_label
        self.setMinimumSize(92, 98)
        self._sig = (value, range_label)

    def set_reading(self, value: float | None, range_label: str | None = None) -> None:
        """value=None shows an empty gauge with a dash (no reading in the database)."""
        self._value = value
        if range_label is not None:
            self._range_label = range_label
        self._data_changed((value, self._range_label))

    def _num(self) -> float:
        return 0.0 if self._value is None else float(self._value)

    def _value_text(self) -> str:
        if self._value is None:
            return "—"
        v = float(self._value)
        val_str = f"{v:,.1f}" if abs(v) < 100 and v % 1 else f"{v:,.0f}"
        return f"{val_str}{self._unit}"

    def paintEvent(self, _event) -> None:
        p = self._begin()
        w, h = self.width(), self.height()
        fs = self._scale()
        f_title, f_range = _font(8 * fs, QFont.Weight.DemiBold), _font(7 * fs)
        fm_t, fm_r = QFontMetrics(f_title), QFontMetrics(f_range)
        title_h = fm_t.height() + 2
        range_h = fm_r.height() if self._range_label else 0

        # Geometry: arc spans 220 deg (from 200 deg clockwise to -20 deg). Its lowest points sit at
        # cy + 0.342*r, so the title goes just below that. Everything is centred as one block.
        r = max(16.0, min((w - 10) / 2.25, (h - title_h - range_h - 12) / 1.5))
        pen_w = max(5.0, r * 0.22)
        r_mid = r - pen_w / 2
        block = 1.0 * r + 0.342 * r + 4 + title_h + range_h
        top = max(2.0, (h - block) / 2)
        cx, cy = w / 2, top + r
        rect = QRectF(cx - r_mid, cy - r_mid, 2 * r_mid, 2 * r_mid)

        p.setPen(QPen(QColor("#E6EFE9"), pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 200 * 16, -220 * 16)

        span = max(self._max - self._min, 1e-6)
        ratio = max(0.0, min(1.0, (self._num() - self._min) / span)) * self._t
        if self._value is not None and ratio > 0:
            c = QColor(self._color)
            grad = QLinearGradient(rect.left(), rect.bottom(), rect.right(), rect.top())
            grad.setColorAt(0, c.darker(112))
            grad.setColorAt(1, c.lighter(122))
            p.setPen(QPen(grad, pen_w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(rect, 200 * 16, int(-220 * 16 * ratio))
            # knob at the current value
            ang = math.radians(200 - 220 * ratio)
            kx, ky = cx + r_mid * math.cos(ang), cy - r_mid * math.sin(ang)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(QPointF(kx, ky), pen_w * 0.26, pen_w * 0.26)

        # Value: centred in the hollow of the arc; the font shrinks instead of clipping
        text = self._value_text()
        inner_w = max(10.0, 2 * (r_mid - pen_w / 2) - 6)
        pt = min(13.0, max(7.0, r * 0.3))
        font = _font(pt, QFont.Weight.ExtraBold)
        while pt > 6.0:
            font.setPointSizeF(pt)
            if QFontMetrics(font).horizontalAdvance(text) <= inner_w:
                break
            pt -= 0.5
        fm_v = QFontMetrics(font)
        p.setFont(font)
        p.setPen(INK if self._value is not None else MUTED)
        p.drawText(QRectF(cx - inner_w / 2, cy - fm_v.height() / 2 - 2, inner_w, fm_v.height() + 2),
                   Qt.AlignmentFlag.AlignCenter, _elide(fm_v, text, inner_w))

        ty = cy + 0.342 * r + 4
        p.setFont(f_title)
        p.setPen(INK_2)
        p.drawText(QRectF(2, ty, w - 4, title_h), Qt.AlignmentFlag.AlignCenter, _elide(fm_t, self._title, w - 4))
        if self._range_label:
            p.setFont(f_range)
            p.setPen(QColor("#6B7D71"))
            p.drawText(QRectF(2, ty + title_h, w - 4, range_h), Qt.AlignmentFlag.AlignCenter,
                       _elide(fm_r, self._range_label, w - 4))
        p.end()


# --------------------------------------------------------------------------------------------------
class DonutChart(_ChartBase):
    """Segmented ring with a centre metric and a legend whose percentages add up to exactly 100%."""

    def __init__(self, center_label: str = "Total", parent=None):
        super().__init__(parent)
        self._data: list[tuple[str, float]] = []
        self._center_label = center_label
        self._center_value = ""
        self.setMinimumHeight(168)

    def set_data(self, data: list[tuple[str, float]], center_value: str = "", center_label: str | None = None) -> None:
        items = [(str(k), float(v)) for k, v in data if float(v) > 0]
        # Show the biggest slices and fold the rest into "Other" so the ring always
        # adds up to 100% of the real data (nothing is silently dropped).
        if len(items) > len(PALETTE):
            items.sort(key=lambda kv: kv[1], reverse=True)
            keep = items[: len(PALETTE) - 1]
            keep.append(("Other", sum(v for _, v in items[len(PALETTE) - 1:])))
            items = keep
        self._data = items
        self._center_value = center_value
        if center_label is not None:
            self._center_label = center_label
        self._data_changed((tuple(items), center_value, self._center_label))

    def _geom(self, w: int, h: int) -> tuple[float, float, float, float]:
        """(ring size, centre x, centre y, ring thickness) - shared by painting and hover hit-testing."""
        ring = max(56.0, min(h - 20, w * 0.5, w - 110 - 36))
        ring = max(30.0, min(ring, w - 20, h - 8))
        margin = min(16.0, max(4.0, (w - ring) / 2))
        thickness = max(10.0, ring * 0.20)
        return ring, margin + ring / 2, h / 2, thickness

    def paintEvent(self, _event) -> None:
        p = self._begin()
        w, h = self.width(), self.height()
        total = sum(v for _, v in self._data)
        if not self._data or total <= 0:
            self._empty(p, "No data available yet")
            return

        fs = self._scale()
        pcts = percentages([v for _, v in self._data])
        ring_size, cx, cy, thickness = self._geom(w, h)
        rect = QRectF(cx - ring_size / 2, cy - ring_size / 2, ring_size, ring_size)
        arc_rect = rect.adjusted(thickness / 2, thickness / 2, -thickness / 2, -thickness / 2)
        gap = 2.0 if len(self._data) > 1 else 0.0          # degrees of air between slices

        # faint track so a one-slice ring still reads as a ring
        p.setPen(QPen(QColor("#EEF4F0"), thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
        p.drawEllipse(arc_rect)

        start = 90.0
        for i, (label, val) in enumerate(self._data):
            sweep = 360.0 * val / total
            draw = (max(0.6, sweep - gap) if len(self._data) > 1 else sweep) * self._t
            hot = self._hover == i
            pen = QPen(QColor(PALETTE[i % len(PALETTE)]).lighter(108 if hot else 100),
                       thickness + (3 if hot else 0), Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            p.drawArc(arc_rect, int((start - gap / 2) * 16), int(-draw * 16))
            start -= sweep

        # Centre text (shrinks to fit the hole; the caption is dropped when the hole is tiny)
        hole = max(8.0, ring_size - 2 * thickness - 6)
        center_val = self._center_value or f"{total:,.0f}"
        pt = min(13.0, max(7.0, ring_size * 0.11))
        f_c = _font(pt, QFont.Weight.ExtraBold)
        while pt > 6.0:
            f_c.setPointSizeF(pt)
            if QFontMetrics(f_c).horizontalAdvance(center_val) <= hole:
                break
            pt -= 0.5
        fm_c = QFontMetrics(f_c)
        f_cl = _font(8 * fs)
        fm_cl = QFontMetrics(f_cl)
        show_caption = hole >= 46 and fm_c.height() + fm_cl.height() <= hole
        block = fm_c.height() + (fm_cl.height() if show_caption else 0)
        p.setFont(f_c)
        p.setPen(INK)
        p.drawText(QRectF(cx - hole / 2, cy - block / 2, hole, fm_c.height()), Qt.AlignmentFlag.AlignCenter,
                   _elide(fm_c, center_val, hole))
        if show_caption:
            p.setFont(f_cl)
            p.setPen(MUTED)
            p.drawText(QRectF(cx - hole / 2, cy - block / 2 + fm_c.height(), hole, fm_cl.height()),
                       Qt.AlignmentFlag.AlignCenter, _elide(fm_cl, self._center_label, hole))

        # ---- Legend: adapts to the space it gets ----
        lx = rect.right() + 22
        avail = w - lx - 10
        if avail < 30:                                   # no room at all: the ring + hover read-out only
            p.end()
            return
        f_leg, f_pct = _font(8 * fs, QFont.Weight.Medium), _font(8 * fs, QFont.Weight.Bold)
        fm_leg, fm_pct = QFontMetrics(f_leg), QFontMetrics(f_pct)
        n = len(self._data)
        max_rows = max(1, int((h - 12) // (fm_leg.height() + 4)))
        rows_data: list[tuple[str, int, int, str]] = []          # (label, colour index, hover id, percent text)
        if n <= max_rows:
            order = list(range(n))
            rows_data = [(self._data[i][0], i, i, f"{pcts[i]}%" if pcts[i] > 0 else "<1%") for i in order]
        elif max_rows >= 2:
            for i in range(max_rows - 1):
                rows_data.append((self._data[i][0], i, i, f"{pcts[i]}%" if pcts[i] > 0 else "<1%"))
            hidden = list(range(max_rows - 1, n))
            rows_data.append((f"+{len(hidden)} more", -1, -1, f"{sum(pcts[i] for i in hidden)}%"))
        else:
            rows_data = [(self._data[0][0], 0, 0, f"{pcts[0]}%" if pcts[0] > 0 else "<1%")]
        row_h = min(28.0, (h - 12) / max(1, len(rows_data)))
        ly = (h - row_h * len(rows_data)) / 2
        pct_w = fm_pct.horizontalAdvance("100%") + 4
        show_names = avail >= pct_w + 16 + 36
        for r, (label, cidx, hid, pct_txt) in enumerate(rows_data):
            y = ly + r * row_h
            color = PALETTE[cidx % len(PALETTE)] if cidx >= 0 else "#A3B2A8"
            hot = hid >= 0 and self._hover == hid
            if hot:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_rgba(color, 28))
                p.drawRoundedRect(QRectF(lx - 6, y + 1, avail + 8, row_h - 2), 6, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(lx, y + row_h / 2 - 4.5, 9, 9), 3, 3)
            if show_names:
                p.setPen(QColor("#24382B"))
                p.setFont(f_leg)
                name_w = avail - pct_w - 20
                p.drawText(QRectF(lx + 16, y, name_w, row_h),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           _elide(fm_leg, label, name_w))
            p.setPen(INK)
            p.setFont(f_pct)
            p.drawText(QRectF(lx + avail - pct_w, y, pct_w, row_h),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, pct_txt)
            if hid >= 0:
                self._hits.append((QRectF(lx - 6, y, avail + 8, row_h), self._tip_for(hid), hid))
        p.end()

    def _tip_for(self, i: int):
        label, val = self._data[i]
        total = sum(v for _, v in self._data) or 1.0
        return lambda: f"<b>{html.escape(label)}</b><br>{fmt_value(val)} &nbsp;({val / total * 100:.1f}%)"

    def mouseMoveEvent(self, event) -> None:
        # slices are hit-tested by angle (the legend rows are regular rectangles)
        pos = event.position()
        total = sum(v for _, v in self._data)
        if self._data and total > 0:
            w, h = self.width(), self.height()
            ring_size, cx, cy, thickness = self._geom(w, h)
            dx, dy = pos.x() - cx, cy - pos.y()
            dist = math.hypot(dx, dy)
            if ring_size / 2 - thickness - 2 <= dist <= ring_size / 2 + 4:
                ang = (90.0 - math.degrees(math.atan2(dy, dx))) % 360.0      # clockwise from 12 o'clock
                acc = 0.0
                for i, (_label, val) in enumerate(self._data):
                    acc += 360.0 * val / total
                    if ang <= acc:
                        if self._hover != i:
                            self._hover = i
                            self.update()
                        if self._tip_id != i:
                            self._tip_id = i
                            QToolTip.showText(event.globalPosition().toPoint(), self._tip_for(i)(), self)
                        return
        super().mouseMoveEvent(event)


# --------------------------------------------------------------------------------------------------
class BarChart(_ChartBase):
    """Single-series bars (one colour per bar) with rounded tops, exact value labels and hover read-out."""

    def __init__(self, unit: str = "kg", parent=None):
        super().__init__(parent)
        self._data: list[tuple[str, float]] = []
        self._unit = unit
        self.setMinimumHeight(175)

    def set_data(self, data: list[tuple[str, float]], unit: str | None = None) -> None:
        self._data = list(data)
        if unit is not None:
            self._unit = unit
        self._data_changed((tuple((str(k), float(v)) for k, v in self._data), self._unit))

    def paintEvent(self, _event) -> None:
        p = self._begin()
        w, h = self.width(), self.height()
        if not self._data:
            self._empty(p, "No harvest data yet")
            return

        fs = self._scale()
        f_ax, f_lbl, f_val = _font(7.5 * fs), _font(8 * fs), _font(8 * fs, QFont.Weight.Bold)
        fm_ax, fm_lbl, fm_val = QFontMetrics(f_ax), QFontMetrics(f_lbl), QFontMetrics(f_val)
        top_pad, bottom = fm_val.height() + 8, fm_lbl.height() + 10
        ph = max(24.0, h - top_pad - bottom)
        n_ticks = max(2, min(5, int(ph // 34) + 1))
        lo, hi, ticks = nice_scale(0.0, max(v for _, v in self._data), n_ticks)
        step = tick_step(ticks)
        left = max(fm_ax.horizontalAdvance(fmt_tick(t, step)) for t in ticks) + 14
        right = 10
        pw = max(20.0, w - left - right)

        def y_of(v: float) -> float:
            return top_pad + ph * (hi - v) / (hi - lo)

        base = y_of(0.0)
        p.setFont(f_ax)
        for t in ticks:
            y = self._snap(y_of(t))
            p.setPen(QPen(BASELINE if t == 0 else GRID, 1, Qt.PenStyle.SolidLine if t == 0 else Qt.PenStyle.DashLine))
            p.drawLine(QPointF(left, y), QPointF(w - right, y))
            p.setPen(AXIS)
            p.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       fmt_tick(t, step))

        n = len(self._data)
        slot = pw / n
        bw = max(3.0, min(52.0, slot * 0.58))
        label_alpha = 0.0 if self._t < 0.75 else (self._t - 0.75) / 0.25
        for i, (label, value) in enumerate(self._data):
            x = left + i * slot + (slot - bw) / 2
            bh = (max(3.0, base - y_of(value)) * self._t) if value > 0 else 0.0
            y = base - bh
            color = QColor(PALETTE[i % len(PALETTE)])
            hot = self._hover == i
            if hot:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(_rgba(PALETTE[i % len(PALETTE)], 22))
                p.drawRoundedRect(QRectF(left + i * slot + 2, top_pad - 4, slot - 4, ph + 4), 6, 6)
            if bh > 0:
                grad = QLinearGradient(x, y, x, base)
                grad.setColorAt(0, color.lighter(118 if hot else 112))
                grad.setColorAt(1, color.darker(105))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(grad)
                p.drawPath(_bar_path(x, y, bw, bh, min(7.0, bw / 2)))

            # value label: full text, then without unit, then compact; skipped (still in the tooltip) if none fits
            unit = f" {self._unit}" if self._unit else ""
            val_txt = _pick(fm_val, [fmt_bar(value) + unit, fmt_bar(value), fmt_compact(value)], slot - 2)
            if val_txt and label_alpha > 0:
                tw = fm_val.horizontalAdvance(val_txt)
                p.setOpacity(label_alpha)
                p.setPen(INK)
                p.setFont(f_val)
                p.drawText(QRectF(left + i * slot + slot / 2 - tw / 2 - 2, y - fm_val.height() - 3, tw + 4, fm_val.height()),
                           Qt.AlignmentFlag.AlignCenter, val_txt)
                p.setOpacity(1.0)
            p.setPen(QColor("#4E6054"))
            p.setFont(f_lbl)
            p.drawText(QRectF(left + i * slot, base + 5, slot, fm_lbl.height()), Qt.AlignmentFlag.AlignCenter,
                       _elide(fm_lbl, label, slot - 4))
            tip = (f"<b>{html.escape(str(label))}</b><br>{fmt_value(value)}"
                   + (f" {html.escape(self._unit)}" if self._unit else ""))
            self._hits.append((QRectF(left + i * slot, top_pad - 4, slot, ph + bottom), tip, i))
        p.end()


# --------------------------------------------------------------------------------------------------
class GroupedBarChart(_ChartBase):
    """Multi-series side-by-side bars (Finance, Reports, Crops, Fields).

    - round axis numbers, dashed gridlines, a clear zero baseline
    - negative values (e.g. a loss) are drawn downwards from the baseline, with room kept for their labels
    - exact value labels above/below bars when they fit (full -> compact -> hover only); never overlapping
    - legend chips measured from the text; they wrap onto a second row instead of disappearing
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._labels: list[str] = []
        self._series: list[tuple[str, str, list[float]]] = []
        self._line_overlay: tuple[str, str, list[float]] | None = None
        self.setMinimumHeight(185)

    def set_data(
        self,
        labels: list[str],
        series: list[tuple[str, str, list[float]]],
        line_overlay: tuple[str, str, list[float]] | None = None,
    ) -> None:
        self._labels = list(labels)
        self._series = list(series)
        self._line_overlay = line_overlay
        sig = (
            tuple(self._labels),
            tuple((n, c, tuple(vs)) for n, c, vs in self._series),
            None if not line_overlay else (line_overlay[0], tuple(line_overlay[2])),
        )
        self._data_changed(sig)

    def paintEvent(self, _event) -> None:
        p = self._begin()
        w, h = self.width(), self.height()
        all_vals = [v for _, _, vs in self._series for v in vs]
        if self._line_overlay:
            all_vals += list(self._line_overlay[2])
        if not self._labels or not all_vals:
            self._empty(p, "No analytics data yet")
            return

        fs = self._scale()
        f_ax, f_lbl, f_val, f_leg = (_font(7.5 * fs), _font(8 * fs), _font(7.5 * fs, QFont.Weight.Bold),
                                     _font(8 * fs, QFont.Weight.Medium))
        fm_ax, fm_lbl, fm_val, fm_leg = map(QFontMetrics, (f_ax, f_lbl, f_val, f_leg))

        legend = [(n, c) for n, c, _ in self._series]
        if self._line_overlay:
            legend.append((self._line_overlay[0], self._line_overlay[1]))

        # first pass: estimate the left margin so the legend can be packed before the plot is measured
        _, _, est_ticks = nice_scale(min(all_vals), max(all_vals), 5)
        est_step = tick_step(est_ticks)
        left_est = max(fm_ax.horizontalAdvance(fmt_tick(t, est_step)) for t in est_ticks) + 16
        rows, name_w, row_h = self._legend_plan([n for n, _ in legend], fm_leg, 14, w - left_est - 12)
        legend_h = len(rows) * row_h + 2

        has_neg = min(all_vals) < 0
        neg_pad = fm_val.height() + 3 if has_neg else 0
        top_pad = legend_h + 12 + fm_val.height()
        bottom = fm_lbl.height() + 12
        ph = max(24.0, h - top_pad - bottom - neg_pad)

        n_ticks = max(2, min(6, int(ph // 34) + 1))
        lo, hi, ticks = nice_scale(min(all_vals), max(all_vals), n_ticks)
        step = tick_step(ticks)
        left = max(fm_ax.horizontalAdvance(fmt_tick(t, step)) for t in ticks) + 16
        right = 12
        pw = max(30.0, w - left - right)

        def y_of(v: float) -> float:
            return top_pad + ph * (hi - v) / (hi - lo)

        zero_y = y_of(0.0)
        plot_bottom = top_pad + ph

        # ---- legend chips ----
        p.setFont(f_leg)
        for r, row in enumerate(rows):
            ry = 2 + r * row_h
            for idx, x_off in row:
                name, color = legend[idx]
                lx = left + x_off
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(color))
                p.drawRoundedRect(QRectF(lx, ry + row_h / 2 - 4.5, 9, 9), 3, 3)
                p.setPen(QColor("#2A3D31"))
                p.drawText(QRectF(lx + 14, ry, name_w[idx] + 4, row_h),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           _elide(fm_leg, name, name_w[idx] + 2))

        # ---- grid + y axis ----
        p.setFont(f_ax)
        for t in ticks:
            y = self._snap(y_of(t))
            zero = abs(t) < 1e-9
            p.setPen(QPen(BASELINE if zero else GRID, 1, Qt.PenStyle.SolidLine if zero else Qt.PenStyle.DashLine))
            p.drawLine(QPointF(left, y), QPointF(w - right, y))
            p.setPen(INK_2 if zero else AXIS)
            p.drawText(QRectF(0, y - 8, left - 7, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       fmt_tick(t, step))

        n_groups = len(self._labels)
        n_series = max(1, len(self._series))
        group_w = pw / n_groups
        gap = 3.0 if group_w >= 36 else 1.0
        bar_w = (group_w * 0.78 - gap * (n_series - 1)) / n_series
        bar_w = max(1.5, min(54.0, bar_w))
        total_bw = n_series * bar_w + (n_series - 1) * gap
        if total_bw > group_w - 1:                              # very many groups: squeeze bars, never overlap neighbours
            gap = 0.0
            bar_w = max(1.0, (group_w - 1) / n_series)
            total_bw = n_series * bar_w
        # a value label may be as wide as the bar plus its gap (neighbouring labels then never touch)
        label_room = (group_w - 4) if n_series == 1 else (bar_w + gap)
        widest = max((fm_lbl.horizontalAdvance(str(l)) for l in self._labels), default=0)
        step_lbl = label_step(n_groups, group_w, widest)
        label_alpha = 0.0 if self._t < 0.75 else (self._t - 0.75) / 0.25

        centers = []
        for gi, lbl in enumerate(self._labels):
            gx = left + gi * group_w + (group_w - total_bw) / 2
            centers.append(left + gi * group_w + group_w / 2)
            hot = self._hover == gi
            if hot:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(20, 83, 45, 16))
                p.drawRoundedRect(QRectF(left + gi * group_w + 2, top_pad - 6, group_w - 4, ph + 8), 7, 7)

            for si, (_, color, vs) in enumerate(self._series):
                val = vs[gi] if gi < len(vs) else 0.0
                bx = gx + si * (bar_w + gap)
                if val == 0:
                    continue
                y_val = y_of(val)
                up = val > 0
                by, bh = (y_val, zero_y - y_val) if up else (zero_y, y_val - zero_y)
                bh = max(2.0, bh) * self._t
                if up:
                    by = zero_y - bh
                c = QColor(color)
                grad = QLinearGradient(bx, by, bx, by + bh)
                if up:
                    grad.setColorAt(0, c.lighter(118 if hot else 112))
                    grad.setColorAt(1, c.darker(104))
                else:
                    grad.setColorAt(0, c.darker(104))
                    grad.setColorAt(1, c.lighter(118 if hot else 112))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(grad)
                p.drawPath(_bar_path(bx, by, bar_w, bh, min(6.0, bar_w / 2), up))

                txt = _pick(fm_val, [fmt_bar(val), fmt_compact(val)], label_room)
                if txt and label_alpha > 0:
                    tw = fm_val.horizontalAdvance(txt)
                    p.setOpacity(label_alpha)
                    p.setFont(f_val)
                    p.setPen(QColor("#1B2D21") if up else QColor("#8A2B2B"))
                    ty = by - fm_val.height() - 1 if up else by + bh + 1
                    p.drawText(QRectF(bx + bar_w / 2 - tw / 2 - 2, ty, tw + 4, fm_val.height()),
                               Qt.AlignmentFlag.AlignCenter, txt)
                    p.setOpacity(1.0)

            if gi % step_lbl == 0:
                p.setPen(QColor("#4E6054"))
                p.setFont(f_lbl)
                lw = max(group_w * step_lbl - 4, 24)
                p.drawText(QRectF(centers[gi] - lw / 2, plot_bottom + neg_pad + 6, lw, fm_lbl.height()),
                           Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                           _elide(fm_lbl, lbl, lw))

            self._hits.append((QRectF(left + gi * group_w, top_pad - 6, group_w, ph + neg_pad + bottom),
                               self._tip_for(gi), gi))

        # Optional trend line overlay (a single point is drawn as a dot)
        if self._line_overlay and self._line_overlay[2]:
            _, color, vs = self._line_overlay
            pts = [QPointF(centers[gi], y_of(v)) for gi, v in enumerate(vs[:n_groups])]
            p.setOpacity(self._t)
            if len(pts) > 1:
                path = QPainterPath(pts[0])
                for pt in pts[1:]:
                    path.lineTo(pt)
                p.setPen(QPen(QColor(color), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(path)
            p.setPen(QPen(QColor("#FFFFFF"), 1.6))
            p.setBrush(QColor(color))
            for pt in pts:
                p.drawEllipse(pt, 3.6, 3.6)
            p.setOpacity(1.0)
        p.end()

    def _tip_for(self, gi: int):
        def build() -> str:
            lbl = self._labels[gi] if gi < len(self._labels) else ""
            rows = "".join(
                f"<tr><td><span style='color:{c}'>&#9632;</span>&nbsp;{html.escape(n)}</td>"
                f"<td align='right'>&nbsp;&nbsp;<b>{fmt_value(vs[gi] if gi < len(vs) else 0.0)}</b></td></tr>"
                for n, c, vs in self._series
            )
            if self._line_overlay and gi < len(self._line_overlay[2]):
                n, c, vs = self._line_overlay
                rows += (f"<tr><td><span style='color:{c}'>&#9644;</span>&nbsp;{html.escape(n)}</td>"
                         f"<td align='right'>&nbsp;&nbsp;<b>{fmt_value(vs[gi])}</b></td></tr>")
            return f"<b>{html.escape(str(lbl))}</b><table>{rows}</table>"
        return build


# --------------------------------------------------------------------------------------------------
class LineChart(_ChartBase):
    """Smooth multi-series line chart: round axis numbers, soft area fill, hover read-out per x position."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._series: list[tuple[str, str, list[float]]] = []
        self._xlabels: list[str] = []
        self.setMinimumHeight(155)

    def set_series(self, series: list[tuple[str, str, list[float]]], xlabels: list[str] | None = None) -> None:
        self._series = list(series)
        self._xlabels = list(xlabels or [])
        self._data_changed((tuple((n, c, tuple(vs)) for n, c, vs in self._series), tuple(self._xlabels)))

    @staticmethod
    def _smooth(pts: list[QPointF], y_min: float, y_max: float) -> QPainterPath:
        """Catmull-Rom curve through every point; control points are clamped so the curve never
        overshoots the real data (no fake peaks or dips)."""
        path = QPainterPath(pts[0])
        if len(pts) == 2:
            path.lineTo(pts[1])
            return path
        for i in range(len(pts) - 1):
            p0, p1, p2 = pts[max(0, i - 1)], pts[i], pts[i + 1]
            p3 = pts[min(len(pts) - 1, i + 2)]
            c1 = QPointF(p1.x() + (p2.x() - p0.x()) / 6, p1.y() + (p2.y() - p0.y()) / 6)
            c2 = QPointF(p2.x() - (p3.x() - p1.x()) / 6, p2.y() - (p3.y() - p1.y()) / 6)
            lo_y, hi_y = min(p1.y(), p2.y()), max(p1.y(), p2.y())
            c1.setY(max(lo_y, min(hi_y, c1.y())))
            c2.setY(max(lo_y, min(hi_y, c2.y())))
            path.cubicTo(c1, c2, p2)
        return path

    def paintEvent(self, _event) -> None:
        p = self._begin()
        w, h = self.width(), self.height()
        values = [v for _, _, vs in self._series for v in vs]
        if not values:
            self._empty(p, "No readings recorded yet")
            return

        fs = self._scale()
        f_ax, f_leg = _font(7.5 * fs), _font(8 * fs, QFont.Weight.Medium)
        fm_ax, fm_leg = QFontMetrics(f_ax), QFontMetrics(f_leg)

        lo_v, hi_v = min(values), max(values)
        if hi_v - lo_v < 1e-9:                       # flat series: give the line some air
            lo_v, hi_v = lo_v - 1, hi_v + 1
        _, _, est_ticks = nice_scale(lo_v, hi_v, 5, include_zero=False)
        est_step = tick_step(est_ticks)
        left_est = max(fm_ax.horizontalAdvance(fmt_tick(t, est_step)) for t in est_ticks) + 16
        rows, name_w, row_h = self._legend_plan([n for n, _, _ in self._series], fm_leg, 17, w - left_est - 22)
        legend_h = len(rows) * row_h

        top, bottom = legend_h + 8, fm_ax.height() + 12
        ph = max(24.0, h - top - bottom)

        n_ticks = max(2, min(6, int(ph // 30) + 1))
        lo, hi, ticks = nice_scale(lo_v, hi_v, n_ticks, include_zero=False)
        step = tick_step(ticks)
        left = max(fm_ax.horizontalAdvance(fmt_tick(t, step)) for t in ticks) + 16
        right = 16
        pw = max(20.0, w - left - right)

        def y_of(v: float) -> float:
            return top + ph * (hi - v) / (hi - lo)

        # legend
        p.setFont(f_leg)
        for r, row in enumerate(rows):
            ry = 2 + r * row_h
            for idx, x_off in row:
                name, colour, _ = self._series[idx]
                lx = left + x_off
                p.setPen(QPen(QColor(colour), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(lx, ry + row_h / 2), QPointF(lx + 12, ry + row_h / 2))
                p.setPen(QColor("#2A3D31"))
                p.drawText(QRectF(lx + 17, ry, name_w[idx] + 4, row_h),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                           _elide(fm_leg, name, name_w[idx] + 2))

        # grid
        p.setFont(f_ax)
        for t in ticks:
            y = self._snap(y_of(t))
            p.setPen(QPen(GRID, 1, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(left, y), QPointF(left + pw, y))
            p.setPen(AXIS)
            p.drawText(QRectF(0, y - 8, left - 7, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       fmt_tick(t, step))

        n_pts = max(len(vs) for _, _, vs in self._series)

        def x_of(i: int, n: int) -> float:
            return left + pw * i / (n - 1) if n > 1 else left + pw / 2

        # hover guide
        if self._hover is not None and self._hover < n_pts:
            gx = self._snap(x_of(self._hover, n_pts))
            p.setPen(QPen(QColor("#B9CBBF"), 1))
            p.drawLine(QPointF(gx, top), QPointF(gx, top + ph))

        # series: area, curve, dots (revealed left to right while the chart glides in)
        p.save()
        if self._t < 1.0:
            p.setClipRect(QRectF(0, 0, left + pw * self._t + 6, h))
        for _, colour, vs in self._series:
            if not vs:
                continue
            pts = [QPointF(x_of(i, len(vs)), y_of(v)) for i, v in enumerate(vs)]
            if len(pts) > 1:
                curve = self._smooth(pts, top, top + ph)
                area = QPainterPath(curve)
                area.lineTo(pts[-1].x(), top + ph)
                area.lineTo(pts[0].x(), top + ph)
                area.closeSubpath()
                fill = QLinearGradient(0, top, 0, top + ph)
                fill.setColorAt(0, _rgba(colour, 52))
                fill.setColorAt(1, _rgba(colour, 4))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fill)
                p.drawPath(area)
                p.setPen(QPen(QColor(colour), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPath(curve)
            # dots only while they are not crowded
            dense = len(pts) > 1 and (pw / (len(pts) - 1)) < 9
            for i, pt in enumerate(pts):
                hot = self._hover == i
                if (not dense) or hot:
                    p.setBrush(QColor("#FFFFFF"))
                    p.setPen(QPen(QColor(colour), 2.0))
                    p.drawEllipse(pt, 4.2 if hot else 3.2, 4.2 if hot else 3.2)
        p.restore()

        # x labels: thinned, and any label that would touch the previous one is left out
        labels = self._xlabels
        if labels:
            n = len(labels)
            widest = max((fm_ax.horizontalAdvance(l) for l in labels if l), default=0)
            slot = pw / (n - 1) if n > 1 else pw
            stp = label_step(n, slot, widest)
            p.setFont(f_ax)
            p.setPen(MUTED)
            last_right = -1e9
            for i, lbl in enumerate(labels):
                if not lbl or i % stp != 0:
                    continue
                tw = fm_ax.horizontalAdvance(lbl)
                x = x_of(i, n)
                x0 = min(max(x - tw / 2 - 2, 0), max(0.0, w - tw - 4))     # keep end labels inside the widget
                if x0 < last_right + 6:
                    continue
                p.drawText(QRectF(x0, top + ph + 6, tw + 4, fm_ax.height()), Qt.AlignmentFlag.AlignCenter, lbl)
                last_right = x0 + tw + 4

        # hover areas: one column per x position
        for i in range(n_pts):
            x = x_of(i, n_pts)
            half = pw / (n_pts - 1) / 2 if n_pts > 1 else pw / 2
            self._hits.append((QRectF(x - half, top, 2 * half, ph + bottom), self._tip_for(i), i))
        p.end()

    def _tip_for(self, i: int):
        def build() -> str:
            head = self._xlabels[i] if i < len(self._xlabels) and self._xlabels[i] else f"Point {i + 1}"
            rows = "".join(
                f"<tr><td><span style='color:{c}'>&#9632;</span>&nbsp;{html.escape(n)}</td>"
                f"<td align='right'>&nbsp;&nbsp;<b>{fmt_value(vs[i])}</b></td></tr>"
                for n, c, vs in self._series if i < len(vs)
            )
            return f"<b>{html.escape(head)}</b><table>{rows}</table>"
        return build
