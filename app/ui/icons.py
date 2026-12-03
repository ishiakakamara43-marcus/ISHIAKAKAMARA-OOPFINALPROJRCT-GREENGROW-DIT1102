"""Pure-PyQt6 vector icons, produce/field illustrations, avatars & scenic banners.

No external image files are required — everything is drawn crisp at any DPI via QPainter.
"""
from __future__ import annotations
from pathlib import Path

import math

from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QImageReader,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
    QGuiApplication,
)
from PyQt6.QtWidgets import QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton, QVBoxLayout, QWidget

from ..services import images as user_images
from ..services.i18n import tr


def _is_light(c: QColor) -> bool:
    return (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) > 190


def _on_color(fg: QColor) -> QColor:
    """Colour for details drawn on top of a filled glyph: white on dark fills, deep green on light/white fills."""
    return QColor("#14532D") if _is_light(fg) else QColor("#FFFFFF")


def _pt(s: float, x: float, y: float) -> QPointF:
    return QPointF(s * x, s * y)


def _draw_glyph(p: QPainter, name: str, s: float, fg: QColor) -> None:
    """Draw a clean vector icon in a [0..s] x [0..s] coordinate box."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(fg, max(1.6, s * 0.085), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name == "leaf":
        path = QPainterPath()
        path.moveTo(s * 0.50, s * 0.86)
        path.cubicTo(s * 0.14, s * 0.72, s * 0.12, s * 0.25, s * 0.48, s * 0.14)
        path.cubicTo(s * 0.54, s * 0.42, s * 0.52, s * 0.66, s * 0.50, s * 0.86)
        light = _is_light(fg)
        left_c, right_c, vein_c = ("#FFFFFF", "#E3F7E9", "#169B46") if light else ("#169B46", "#69D84F", "#FFFFFF")
        p.setBrush(QColor(left_c))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(path)
        path2 = QPainterPath()
        path2.moveTo(s * 0.50, s * 0.86)
        path2.cubicTo(s * 0.86, s * 0.72, s * 0.88, s * 0.25, s * 0.54, s * 0.14)
        path2.cubicTo(s * 0.48, s * 0.42, s * 0.48, s * 0.66, s * 0.50, s * 0.86)
        p.setBrush(QColor(right_c))
        p.drawPath(path2)
        p.setPen(QPen(QColor(vein_c), max(1.2, s * 0.06), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(s * 0.50, s * 0.86), QPointF(s * 0.50, s * 0.35))
        return

    if name == "dashboard":
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        poly = QPolygonF([QPointF(s * 0.5, s * 0.14), QPointF(s * 0.88, s * 0.48), QPointF(s * 0.12, s * 0.48)])
        p.drawPolygon(poly)
        p.drawRoundedRect(QRectF(s * 0.22, s * 0.46, s * 0.56, s * 0.38), 2, 2)
        p.setBrush(_on_color(fg))
        p.drawRoundedRect(QRectF(s * 0.42, s * 0.58, s * 0.16, s * 0.26), 1.5, 1.5)
    elif name == "greenhouse":
        path = QPainterPath()
        path.moveTo(s * 0.16, s * 0.84)
        path.lineTo(s * 0.16, s * 0.46)
        path.lineTo(s * 0.50, s * 0.18)
        path.lineTo(s * 0.84, s * 0.46)
        path.lineTo(s * 0.84, s * 0.84)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(s * 0.50, s * 0.18), QPointF(s * 0.50, s * 0.84))
        p.drawLine(QPointF(s * 0.16, s * 0.56), QPointF(s * 0.84, s * 0.56))
    elif name == "field":
        plot = QPolygonF([_pt(s, 0.32, 0.24), _pt(s, 0.68, 0.24), _pt(s, 0.90, 0.82), _pt(s, 0.10, 0.82)])
        p.drawPolygon(plot)
        for k in (0.25, 0.5, 0.75):
            p.drawLine(_pt(s, 0.32 + 0.36 * k, 0.24), _pt(s, 0.10 + 0.80 * k, 0.82))
        p.drawLine(_pt(s, 0.21, 0.53), _pt(s, 0.79, 0.53))
    elif name == "crop":
        p.drawLine(_pt(s, 0.50, 0.86), _pt(s, 0.50, 0.42))
        p.drawLine(_pt(s, 0.30, 0.86), _pt(s, 0.70, 0.86))
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        left = QPainterPath()
        left.moveTo(s * 0.50, s * 0.54)
        left.cubicTo(s * 0.38, s * 0.52, s * 0.22, s * 0.46, s * 0.18, s * 0.26)
        left.cubicTo(s * 0.40, s * 0.22, s * 0.54, s * 0.34, s * 0.50, s * 0.54)
        p.drawPath(left)
        right = QPainterPath()
        right.moveTo(s * 0.50, s * 0.42)
        right.cubicTo(s * 0.62, s * 0.40, s * 0.78, s * 0.34, s * 0.84, s * 0.14)
        right.cubicTo(s * 0.60, s * 0.10, s * 0.46, s * 0.24, s * 0.50, s * 0.42)
        p.drawPath(right)
    elif name == "task":
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.16, s * 0.64, s * 0.70), 3, 3)
        p.drawLine(QPointF(s * 0.34, s * 0.16), QPointF(s * 0.66, s * 0.16))
        p.drawLine(QPointF(s * 0.30, s * 0.42), QPointF(s * 0.38, s * 0.50))
        p.drawLine(QPointF(s * 0.38, s * 0.50), QPointF(s * 0.54, s * 0.34))
        p.drawLine(QPointF(s * 0.30, s * 0.66), QPointF(s * 0.68, s * 0.66))
    elif name == "harvest":
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.44, s * 0.64, s * 0.40), 4, 4)
        p.drawArc(QRectF(s * 0.30, s * 0.18, s * 0.40, s * 0.46), 0, 180 * 16)
        p.drawLine(QPointF(s * 0.36, s * 0.56), QPointF(s * 0.36, s * 0.74))
        p.drawLine(QPointF(s * 0.50, s * 0.56), QPointF(s * 0.50, s * 0.74))
        p.drawLine(QPointF(s * 0.64, s * 0.56), QPointF(s * 0.64, s * 0.74))
    elif name == "climate":
        p.drawRoundedRect(QRectF(s * 0.40, s * 0.14, s * 0.20, s * 0.52), s * 0.10, s * 0.10)
        p.setBrush(fg)
        p.drawEllipse(QRectF(s * 0.32, s * 0.58, s * 0.36, s * 0.30))
    elif name == "inventory":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.28, s * 0.68, s * 0.56), 3, 3)
        p.drawLine(QPointF(s * 0.16, s * 0.44), QPointF(s * 0.84, s * 0.44))
        p.drawLine(QPointF(s * 0.50, s * 0.28), QPointF(s * 0.50, s * 0.84))
        p.drawLine(QPointF(s * 0.28, s * 0.18), QPointF(s * 0.72, s * 0.18))
    elif name == "worker":
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.35, s * 0.18, s * 0.30, s * 0.30))
        p.drawChord(QRectF(s * 0.16, s * 0.52, s * 0.68, s * 0.52), 0, 180 * 16)
    elif name == "farmer":
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(s * 0.22, s * 0.22, s * 0.56, s * 0.09), 3, 3)
        p.drawEllipse(QRectF(s * 0.35, s * 0.26, s * 0.30, s * 0.28))
        p.drawChord(QRectF(s * 0.16, s * 0.56, s * 0.68, s * 0.48), 0, 180 * 16)
    elif name == "finance":
        p.drawRoundedRect(QRectF(s * 0.18, s * 0.20, s * 0.64, s * 0.64), 6, 6)
        f = QFont("Segoe UI")
        f.setPixelSize(max(8, int(s * 0.46)))
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.drawText(QRectF(0, 0, s, s), Qt.AlignmentFlag.AlignCenter, "$")
    elif name in ("reports", "chart"):
        p.drawLine(QPointF(s * 0.16, s * 0.82), QPointF(s * 0.84, s * 0.82))
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(s * 0.22, s * 0.54, s * 0.14, s * 0.26), 2, 2)
        p.drawRoundedRect(QRectF(s * 0.43, s * 0.36, s * 0.14, s * 0.44), 2, 2)
        p.drawRoundedRect(QRectF(s * 0.64, s * 0.20, s * 0.14, s * 0.60), 2, 2)
    elif name == "calendar":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.22, s * 0.68, s * 0.64), 4, 4)
        p.drawLine(QPointF(s * 0.16, s * 0.40), QPointF(s * 0.84, s * 0.40))
        p.drawLine(QPointF(s * 0.34, s * 0.14), QPointF(s * 0.34, s * 0.28))
        p.drawLine(QPointF(s * 0.66, s * 0.14), QPointF(s * 0.66, s * 0.28))
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        for rx in (0.30, 0.47, 0.64):
            p.drawRect(QRectF(s * rx, s * 0.52, s * 0.08, s * 0.08))
            p.drawRect(QRectF(s * rx, s * 0.68, s * 0.08, s * 0.08))
    elif name == "settings":
        cx = cy = s * 0.5
        r_tip, r_root, teeth = s * 0.42, s * 0.32, 8
        pts = []
        for k in range(teeth):
            a0 = math.radians(k * 360 / teeth)
            hb = math.radians(360 / teeth * 0.30)
            ht = math.radians(360 / teeth * 0.20)
            for ang, r in ((a0 - hb, r_root), (a0 - ht, r_tip), (a0 + ht, r_tip), (a0 + hb, r_root)):
                pts.append(QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r))
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(QPolygonF(pts))
        p.setBrush(_on_color(fg))
        p.drawEllipse(QPointF(cx, cy), s * 0.13, s * 0.13)
    elif name == "shield_lock":
        path = QPainterPath()
        path.moveTo(s * 0.50, s * 0.08)
        path.lineTo(s * 0.86, s * 0.22)
        path.lineTo(s * 0.86, s * 0.52)
        path.cubicTo(s * 0.86, s * 0.76, s * 0.50, s * 0.92, s * 0.50, s * 0.92)
        path.cubicTo(s * 0.50, s * 0.92, s * 0.14, s * 0.76, s * 0.14, s * 0.52)
        path.lineTo(s * 0.14, s * 0.22)
        path.closeSubpath()
        grad = QLinearGradient(0, 0, s, s)
        grad.setColorAt(0, QColor("#18A34A"))
        grad.setColorAt(1, QColor("#0F6A2E"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawPath(path)
        p.setPen(QPen(QColor("#FFFFFF"), max(2.2, s * 0.07)))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(s * 0.36, s * 0.28, s * 0.28, s * 0.28), 0, 180 * 16)
        p.setBrush(QColor("#FFFFFF"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(s * 0.32, s * 0.44, s * 0.36, s * 0.28), 4, 4)
        p.setBrush(QColor("#14532D"))
        p.drawEllipse(QPointF(s * 0.50, s * 0.55), s * 0.045, s * 0.045)
        p.drawRect(QRectF(s * 0.48, s * 0.56, s * 0.04, s * 0.09))
    elif name == "alert":
        poly = QPolygonF([QPointF(s * 0.5, s * 0.14), QPointF(s * 0.88, s * 0.84), QPointF(s * 0.12, s * 0.84)])
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPolygon(poly)
        p.setPen(QPen(_on_color(fg), max(2.0, s * 0.09), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(s * 0.5, s * 0.38), QPointF(s * 0.5, s * 0.60))
        p.drawPoint(QPointF(s * 0.5, s * 0.72))
    elif name == "check":
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.12, s * 0.12, s * 0.76, s * 0.76))
        p.setPen(QPen(_on_color(fg), max(2.0, s * 0.10), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawLine(QPointF(s * 0.30, s * 0.52), QPointF(s * 0.44, s * 0.66))
        p.drawLine(QPointF(s * 0.44, s * 0.66), QPointF(s * 0.72, s * 0.36))
    elif name == "clock":
        p.drawEllipse(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72))
        p.drawLine(QPointF(s * 0.50, s * 0.50), QPointF(s * 0.50, s * 0.28))
        p.drawLine(QPointF(s * 0.50, s * 0.50), QPointF(s * 0.68, s * 0.56))
    elif name == "bell":
        p.drawArc(QRectF(s * 0.26, s * 0.18, s * 0.48, s * 0.52), 0, 180 * 16)
        p.drawLine(QPointF(s * 0.26, s * 0.44), QPointF(s * 0.20, s * 0.70))
        p.drawLine(QPointF(s * 0.74, s * 0.44), QPointF(s * 0.80, s * 0.70))
        p.drawLine(QPointF(s * 0.18, s * 0.70), QPointF(s * 0.82, s * 0.70))
        p.drawArc(QRectF(s * 0.42, s * 0.70, s * 0.16, s * 0.14), 180 * 16, 180 * 16)
    elif name == "lock":
        p.drawArc(QRectF(s * 0.32, s * 0.16, s * 0.36, s * 0.36), 0, 180 * 16)
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(s * 0.22, s * 0.44, s * 0.56, s * 0.40), 4, 4)
        p.setBrush(_on_color(fg))
        p.drawEllipse(QPointF(s * 0.50, s * 0.62), s * 0.06, s * 0.06)
    elif name == "droplet":
        path = QPainterPath()
        path.moveTo(s * 0.50, s * 0.14)
        path.cubicTo(s * 0.82, s * 0.50, s * 0.82, s * 0.86, s * 0.50, s * 0.86)
        path.cubicTo(s * 0.18, s * 0.86, s * 0.18, s * 0.50, s * 0.50, s * 0.14)
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(path)
    elif name == "sun":
        p.setBrush(fg)
        p.drawEllipse(QPointF(s * 0.50, s * 0.50), s * 0.20, s * 0.20)
        for i in range(8):
            ang = math.radians(i * 45)
            p.drawLine(
                QPointF(s * 0.50 + math.cos(ang) * s * 0.28, s * 0.50 + math.sin(ang) * s * 0.28),
                QPointF(s * 0.50 + math.cos(ang) * s * 0.40, s * 0.50 + math.sin(ang) * s * 0.40),
            )
    elif name == "info":
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.12, s * 0.12, s * 0.76, s * 0.76))
        p.setPen(QPen(_on_color(fg), max(2.0, s * 0.10), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(_pt(s, 0.50, 0.46), _pt(s, 0.50, 0.68))
        p.drawPoint(_pt(s, 0.50, 0.32))
    elif name == "area":
        p.drawRoundedRect(QRectF(s * 0.16, s * 0.16, s * 0.68, s * 0.68), 3, 3)
        p.drawLine(_pt(s, 0.32, 0.68), _pt(s, 0.68, 0.32))
        p.drawLine(_pt(s, 0.68, 0.32), _pt(s, 0.68, 0.48))
        p.drawLine(_pt(s, 0.68, 0.32), _pt(s, 0.52, 0.32))
        p.drawLine(_pt(s, 0.32, 0.68), _pt(s, 0.32, 0.52))
        p.drawLine(_pt(s, 0.32, 0.68), _pt(s, 0.48, 0.68))
    elif name == "trend":
        p.drawPolyline(QPolygonF([_pt(s, 0.12, 0.72), _pt(s, 0.38, 0.46), _pt(s, 0.54, 0.60), _pt(s, 0.86, 0.26)]))
        p.drawLine(_pt(s, 0.86, 0.26), _pt(s, 0.66, 0.26))
        p.drawLine(_pt(s, 0.86, 0.26), _pt(s, 0.86, 0.46))
    elif name == "receipt":
        path = QPainterPath()
        path.moveTo(s * 0.22, s * 0.14)
        path.lineTo(s * 0.78, s * 0.14)
        path.lineTo(s * 0.78, s * 0.86)
        for x, y in ((0.68, 0.78), (0.58, 0.86), (0.50, 0.78), (0.42, 0.86), (0.32, 0.78), (0.22, 0.86)):
            path.lineTo(s * x, s * y)
        path.closeSubpath()
        p.drawPath(path)
        for y in (0.32, 0.46, 0.60):
            p.drawLine(_pt(s, 0.34, y), _pt(s, 0.66, y))
    elif name == "flask":
        path = QPainterPath()
        path.moveTo(s * 0.40, s * 0.14)
        path.lineTo(s * 0.40, s * 0.40)
        path.lineTo(s * 0.18, s * 0.78)
        path.lineTo(s * 0.24, s * 0.86)
        path.lineTo(s * 0.76, s * 0.86)
        path.lineTo(s * 0.82, s * 0.78)
        path.lineTo(s * 0.60, s * 0.40)
        path.lineTo(s * 0.60, s * 0.14)
        p.drawPath(path)
        p.drawLine(_pt(s, 0.34, 0.14), _pt(s, 0.66, 0.14))
        p.drawLine(_pt(s, 0.30, 0.64), _pt(s, 0.70, 0.64))
    elif name == "mail":
        p.drawRoundedRect(QRectF(s * 0.12, s * 0.24, s * 0.76, s * 0.52), 4, 4)
        p.drawPolyline(QPolygonF([_pt(s, 0.14, 0.28), _pt(s, 0.50, 0.55), _pt(s, 0.86, 0.28)]))
    elif name == "phone":
        p.drawRoundedRect(QRectF(s * 0.28, s * 0.12, s * 0.44, s * 0.76), 5, 5)
        p.drawLine(_pt(s, 0.42, 0.24), _pt(s, 0.58, 0.24))
        p.setBrush(fg)
        p.drawEllipse(_pt(s, 0.50, 0.76), s * 0.04, s * 0.04)
    elif name == "percent":
        p.drawLine(_pt(s, 0.76, 0.18), _pt(s, 0.24, 0.82))
        p.drawEllipse(_pt(s, 0.30, 0.30), s * 0.11, s * 0.11)
        p.drawEllipse(_pt(s, 0.70, 0.70), s * 0.11, s * 0.11)
    else:
        p.setBrush(fg)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(s * 0.22, s * 0.22, s * 0.56, s * 0.56))


def _icon_dpr() -> float:
    """Render icons at >= 2x so they stay sharp on HiDPI screens (and in QIcon/QLabel at 1x)."""
    scr = QGuiApplication.primaryScreen()
    return max(2.0, math.ceil(scr.devicePixelRatio())) if scr is not None else 2.0


def make_pixmap(name: str, size: int = 24, color: str = "#169B46") -> QPixmap:
    dpr = _icon_dpr()
    px = int(round(size * dpr))
    pm = QPixmap(px, px)
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    _draw_glyph(p, name, float(size), QColor(color))
    p.end()
    return pm


def make_icon(name: str, size: int = 20, color: str = "#169B46") -> QIcon:
    return QIcon(make_pixmap(name, size, color))


def make_avatar(name: str, size: int = 34, bg: str | None = None) -> QPixmap:
    """Draw a crisp circular initials avatar."""
    palette = ["#169B46", "#2563EB", "#D97706", "#7C3AED", "#0D9488", "#DC2626"]
    initials = "".join(w[0].upper() for w in (name or "GG").split()[:2]) or "GG"
    chosen = bg or palette[sum(ord(c) for c in (name or "G")) % len(palette)]
    dpr = _icon_dpr()
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    grad = QLinearGradient(0, 0, size, size)
    c1 = QColor(chosen)
    grad.setColorAt(0, c1.lighter(115))
    grad.setColorAt(1, c1.darker(115))
    p.setPen(QPen(QColor("#FFFFFF"), 2))
    p.setBrush(grad)
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.setPen(QColor("#FFFFFF"))
    p.setFont(QFont("Segoe UI", max(8, int(size * 0.34)), QFont.Weight.Bold))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, initials)
    p.end()
    return pm


def make_person_photo(photo: QPixmap, size: int = 34) -> QPixmap:
    """A worker's / farmer's picture inside a perfect circle, like CSS ``object-fit: contain``.

    The WHOLE picture is shown: it is scaled (keeping its proportions, never stretched or cropped) so that its
    longer side spans the full circle (``object-fit: contain``); the shorter side is centred with a soft tint.
    """
    dpr = _icon_dpr()
    target = max(1, int(size * dpr))
    pm = QPixmap(target, target)
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    circle = QRectF(0.5, 0.5, size - 1, size - 1)
    clip = QPainterPath()
    clip.addEllipse(circle)
    p.setClipPath(clip)
    p.fillRect(QRectF(0, 0, size, size), QColor("#EEF5F0"))
    pw, ph = max(1, photo.width()), max(1, photo.height())
    fit = (size - 1) / max(pw, ph)                 # object-fit: contain - longer side fills the circle's box
    w, h = pw * fit, ph * fit
    scaled = photo.scaled(max(1, round(w * dpr)), max(1, round(h * dpr)), Qt.AspectRatioMode.IgnoreAspectRatio,
                          Qt.TransformationMode.SmoothTransformation)   # same ratio as the original: no distortion
    p.drawPixmap(QRectF((size - w) / 2, (size - h) / 2, w, h), scaled, QRectF(0, 0, scaled.width(), scaled.height()))
    p.setClipping(False)
    p.setPen(QPen(QColor("#D5E5DA"), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(circle)
    p.end()
    return pm


def make_person_photo_full(photo: QPixmap, max_w: int, max_h: int) -> QPixmap:
    """Large version for the profile pop-up: the same whole-picture circle, sized to fit the given box."""
    return make_person_photo(photo, max(40, min(max_w, max_h)))


def person_photo(entity) -> QPixmap | None:
    slot = user_images.entity_slot(entity)
    photo = resolve_photo(slot) if slot else None
    return photo if photo is not None and not photo.isNull() else None


def person_avatar(entity, size: int = 34) -> QPixmap:
    """A worker's / farmer's own picture (whole picture, uncropped) or the initials avatar when none was uploaded."""
    photo = person_photo(entity)
    if photo is not None:
        return make_person_photo(photo, size)
    return make_avatar(getattr(entity, "full_name", "") or "GG", size)


def make_crop_artwork(crop_name: str, width: int = 190, height: int = 76) -> QPixmap:
    """Draw a vivid, charming illustrated header banner for a crop card."""
    n = (crop_name or "").lower()
    pm = QPixmap(width, height)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, width, height), 10, 10)
    p.setClipPath(clip)

    # Lush garden backdrop
    bg = QLinearGradient(0, 0, 0, height)
    bg.setColorAt(0, QColor("#DDF6D5"))
    bg.setColorAt(0.55, QColor("#67C552"))
    bg.setColorAt(1, QColor("#247A37"))
    p.fillRect(0, 0, width, height, bg)

    # Soft sunlit bokeh circles
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 45))
    p.drawEllipse(QPointF(width * 0.2, height * 0.2), 26, 26)
    p.drawEllipse(QPointF(width * 0.82, height * 0.15), 22, 22)

    # Draw stylized produce
    if "tomato" in n:
        for cx, cy, r in ((width * 0.30, height * 0.62, 22), (width * 0.54, height * 0.56, 25), (width * 0.74, height * 0.66, 20)):
            g = QRadialGradient(cx - 5, cy - 6, r * 1.2)
            g.setColorAt(0, QColor("#FF6B57"))
            g.setColorAt(0.7, QColor("#DC2626"))
            g.setColorAt(1, QColor("#991B1B"))
            p.setBrush(g)
            p.drawEllipse(QPointF(cx, cy), r, r * 0.88)
            p.setBrush(QColor("#15803D"))
            p.drawEllipse(QPointF(cx, cy - r * 0.78), 7, 3.5)
    elif "onion" in n:
        for cx, cy, r in ((width * 0.30, height * 0.64, 21), (width * 0.52, height * 0.58, 24), (width * 0.74, height * 0.66, 19)):
            g = QRadialGradient(cx - 4, cy - 5, r * 1.2)
            g.setColorAt(0, QColor("#E879F9"))
            g.setColorAt(0.65, QColor("#9333EA"))
            g.setColorAt(1, QColor("#581C87"))
            p.setBrush(g)
            p.drawEllipse(QPointF(cx, cy), r, r * 0.92)
    elif "pepper" in n:
        colors = [("#EF4444", "#B91C1C"), ("#FACC15", "#CA8A04"), ("#22C55E", "#15803D")]
        for (cx, cy, r), (c1, c2) in zip(((width * 0.30, height * 0.60, 20), (width * 0.52, height * 0.56, 22), (width * 0.74, height * 0.62, 19)), colors):
            g = QLinearGradient(cx, cy - r, cx, cy + r)
            g.setColorAt(0, QColor(c1))
            g.setColorAt(1, QColor(c2))
            p.setBrush(g)
            p.drawRoundedRect(QRectF(cx - r * 0.8, cy - r, r * 1.6, r * 1.8), 10, 10)
            p.setBrush(QColor("#14532D"))
            p.drawRect(QRectF(cx - 2.5, cy - r - 6, 5, 8))
    elif "cucumber" in n:
        for cx, cy, ang in ((width * 0.35, height * 0.56, -18), (width * 0.58, height * 0.62, -12), (width * 0.50, height * 0.74, 8)):
            p.save()
            p.translate(cx, cy)
            p.rotate(ang)
            g = QLinearGradient(-34, -10, 34, 10)
            g.setColorAt(0, QColor("#4ADE80"))
            g.setColorAt(0.5, QColor("#15803D"))
            g.setColorAt(1, QColor("#14532D"))
            p.setBrush(g)
            p.drawRoundedRect(QRectF(-34, -10, 68, 20), 10, 10)
            p.restore()
    elif "lettuce" in n or "spinach" in n:
        c_hi = "#BEF264" if "lettuce" in n else "#4ADE80"
        c_lo = "#4D7C0F" if "lettuce" in n else "#14532D"
        for cx, cy, r in ((width * 0.34, height * 0.64, 24), (width * 0.52, height * 0.54, 28), (width * 0.68, height * 0.64, 23)):
            g = QRadialGradient(cx, cy - 4, r)
            g.setColorAt(0, QColor(c_hi))
            g.setColorAt(1, QColor(c_lo))
            p.setBrush(g)
            p.drawEllipse(QPointF(cx, cy), r, r * 0.85)
    else:
        for cx, cy, r in ((width * 0.35, height * 0.62, 22), (width * 0.55, height * 0.56, 25), (width * 0.72, height * 0.64, 20)):
            g = QRadialGradient(cx, cy - 4, r)
            g.setColorAt(0, QColor("#86EFAC"))
            g.setColorAt(1, QColor("#15803D"))
            p.setBrush(g)
            p.drawEllipse(QPointF(cx, cy), r, r * 0.85)

    p.end()
    return pm

def load_crop_image(crop_name, width, height):
    image_names = {
        "tomatoes": "tomatoes.jpg",
        "onions": "onions.jpg",
        "bell peppers": "bell_peppers.jpg",
        "cucumbers": "cucumbers.jpg",
        "lettuce": "lettuce.jpg",
        "spinach": "spinach.jpg",
    }

    filename = image_names.get(crop_name.lower())

    if not filename:
        return make_crop_artwork(crop_name, width, height)

    image_path = (
        Path(__file__).resolve().parents[2]
        / "assets" / "images" / filename
    )

    pixmap = QPixmap(str(image_path))

    if pixmap.isNull():
        return make_crop_artwork(crop_name, width, height)

    return pixmap.scaled(
        width,
        height,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation
    )

# ----------------------------------------------------------------------------
# Real photo support  (assets/images/)
# ----------------------------------------------------------------------------
# .../greengrow/app/ui/icons.py -> parents[2] == .../greengrow (independent of the cwd)
IMAGES_DIR = Path(__file__).resolve().parents[2] / "assets" / "images"
_PIXMAP_CACHE: dict[str, QPixmap | None] = {}

# Banner text colour on photos:  "green" = dark green text with a thin white outline (default)
#                                "white" = white text with a thin dark outline
BANNER_TEXT_MODE = "green"
# Banner height limits (the banner grows/shrinks so the whole picture shows without being cropped)
BANNER_MIN_HEIGHT = 120
BANNER_MAX_HEIGHT = 230
# Fixed banner heights (px): Dashboard and Settings are identical; every section in between is
# slightly taller, but never oversized.
BANNER_COMPACT_HEIGHT = 110     # Dashboard + Settings
BANNER_SECTION_HEIGHT = 130     # Greenhouses ... Inventory Management
BANNER_COMPACT_TITLES = ("dashboard", "settings")
# Picture shown at the bottom of the sidebar
PROMO_IMAGE = "farm.jpg"
# Login window background (assets/images/)
LOGIN_PHOTO = "farmland.jpg"

# Page title (lower-case) -> banner photo
BANNER_IMAGES = {
    "dashboard": "dashboard_banner.jpg",
    "greenhouses": "greenhouses_banner.jpg",
    "fields": "fields_banner.jpg",
    "crops": "crops_and_varieties.jpg",
    "tasks": "tasks.jpg",
    "harvests": "harvest_banner.jpg",
    "climate": "climate_banner.jpg",
    "workers": "workers_banner.jpg",
    "farmers": "farmers.jpg",
    "finance management": "finance_banner.jpg",
    "reports & analytics": "report_and_analytics_banner.jpg",
    "farm calendar": "farm_calendar_banner.jpg",
    "inventory management": "inventry_banner.jpg",  # (file name is spelled 'inventry')
    "settings": "settings_banner.jpg",
}


def load_photo(filename: str) -> QPixmap | None:
    """Load assets/images/<filename> once (huge photos are shrunk so painting stays fast).

    Returns None (and prints why) if the file is missing or unreadable.
    """
    if filename in _PIXMAP_CACHE:
        return _PIXMAP_CACHE[filename]
    path = IMAGES_DIR / filename
    if not path.is_file() and IMAGES_DIR.is_dir():
        for cand in IMAGES_DIR.iterdir():          # tolerate different upper/lower case or .jpeg/.jpg
            if cand.stem.lower() == Path(filename).stem.lower():
                path = cand
                break
    pm: QPixmap | None = None
    if not path.is_file():
        print(f"[GreenGrow] Image not found: {path}")
    else:
        loaded = QPixmap(str(path))
        if loaded.isNull():
            print(f"[GreenGrow] Image could not be decoded: {path}")
        else:
            if loaded.width() > 2800:
                loaded = loaded.scaledToWidth(2800, Qt.TransformationMode.SmoothTransformation)
            pm = loaded
    _PIXMAP_CACHE[filename] = pm
    return pm



# ----------------------------------------------------------------------------
# Pictures the user replaced inside the application (user_images/)
# ----------------------------------------------------------------------------
class _ImageBus(QObject):
    """Tells banners / the sidebar picture to redraw when a picture was replaced or reset."""

    changed = pyqtSignal(str)  # slot name ("" = everything)


IMAGE_BUS = _ImageBus()
_USER_PM_CACHE: dict[tuple, QPixmap | None] = {}


def load_photo_file(path: Path) -> QPixmap | None:
    """Load a picture from any path. Honours camera rotation (EXIF); huge photos are shrunk smoothly."""
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except OSError:
        return None
    if key in _USER_PM_CACHE:
        return _USER_PM_CACHE[key]
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    img = reader.read()
    pm: QPixmap | None = None
    if not img.isNull():
        pm = QPixmap.fromImage(img)
        if pm.width() > 2800:
            pm = pm.scaledToWidth(2800, Qt.TransformationMode.SmoothTransformation)
    if len(_USER_PM_CACHE) > 40:
        _USER_PM_CACHE.clear()
    _USER_PM_CACHE[key] = pm
    return pm


def resolve_photo(slot: str | None, *default_files: str | None) -> QPixmap | None:
    """The user's own picture for *slot* if there is one, otherwise the first built-in file that loads."""
    override = user_images.get_override(slot)
    if override is not None:
        pm = load_photo_file(override)
        if pm is not None:
            return pm
    for name in default_files:
        if name:
            pm = load_photo(name)
            if pm is not None:
                return pm
    return None


def card_default_files(kind: str, key: str) -> list[str | None]:
    key_l = (key or "").strip().lower()
    if kind == "greenhouse":
        return [_GREENHOUSE_FILES.get(key_l), "greenhouse_01.jpg", "greenhouses_banner.jpg"]
    if kind == "field":
        return list(_FIELD_FILES.get(key_l, [])) + ["fields.jpg", "farmland.jpg"]
    return [_CROP_FILES.get(key_l)]


def card_photo(kind: str, key: str, slot: str | None = None) -> QPixmap | None:
    """Current picture of a crop / greenhouse / field card (user's replacement first, then the built-in one)."""
    return resolve_photo(slot, *card_default_files(kind, key))


def can_edit_images() -> bool:
    return bool(_EDIT_STATE["enabled"])


_EDIT_STATE = {"enabled": False}


def set_image_editing(enabled: bool) -> None:
    """Called once after login: only users who may edit records see the 'Change image' buttons."""
    _EDIT_STATE["enabled"] = bool(enabled)


def choose_and_set_image(parent, slot: str, title: str = "Choose a new image") -> bool:
    """Ask for a picture on the computer and store it for *slot*. Returns True if it was replaced."""
    path, _ = QFileDialog.getOpenFileName(parent, title, "", user_images.FILE_DIALOG_FILTER)
    if not path:
        return False
    try:
        user_images.validate_source(path)
        probe = QImageReader(path)
        if not probe.canRead():
            raise user_images.ImageError("That picture could not be opened. Please choose a PNG or JPG image.")
        user_images.set_override(slot, path)
    except (user_images.ImageError, OSError) as exc:
        QMessageBox.warning(parent, "Change image", str(exc))
        return False
    IMAGE_BUS.changed.emit(slot)
    return True


def reset_image(slot: str) -> bool:
    if user_images.clear_override(slot):
        IMAGE_BUS.changed.emit(slot)
        return True
    return False


_SCALE_CACHE: dict[tuple, QPixmap] = {}
_EDGE_CACHE: dict[int, tuple[QColor, QColor]] = {}


def _edge_colors(pm: QPixmap) -> tuple[QColor, QColor]:
    """Average colour of the top and bottom rows of a picture (used to fill spare space cleanly)."""
    key = pm.cacheKey()
    got = _EDGE_CACHE.get(key)
    if got is None:
        img = pm.toImage().scaled(8, 8, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        def avg(y: int) -> QColor:
            r = g = b = 0
            for x in range(img.width()):
                c = img.pixelColor(x, y)
                r += c.red(); g += c.green(); b += c.blue()
            n = img.width()
            return QColor(r // n, g // n, b // n)
        got = (avg(0), avg(img.height() - 1))
        _EDGE_CACHE[key] = got
    return got


# How much the picture may be stretched (each way) so less of it has to be cropped. 0 = never distort.
COVER_MAX_STRETCH = 0.0   # 0 = pictures are never stretched or squeezed (only cropped), so nothing is distorted
# Where the crop is anchored vertically (0 = keep the top, 0.5 = centre). ~0.35 keeps heads/faces in view.
COVER_FOCUS_Y = 0.35


def draw_cover(p: QPainter, pm: QPixmap, w: int, h: int) -> None:
    """Fill the whole w x h card with the picture, showing as much of it as possible.

    * No empty space: the card is always completely filled.
    * Minimal cropping: the picture is first stretched by a small, barely visible amount
      (at most COVER_MAX_STRETCH) towards the card's shape; only what still doesn't fit is cropped.
    * Sharp: scaled at the screen's real pixel density.
    """
    if w <= 0 or h <= 0 or pm.isNull():
        return
    dpr = max(1.0, p.device().devicePixelRatioF())
    key = (pm.cacheKey(), w, h, dpr)
    cached = _SCALE_CACHE.get(key)
    if cached is None:
        iw, ih = pm.width(), pm.height()
        # uniform scale that covers the card
        k = max(w / iw, h / ih)
        sw, sh = iw * k, ih * k                      # size after plain "cover" scaling
        # squeeze the over-sized side by up to COVER_MAX_STRETCH to reduce the crop
        if sw > w:
            sw = max(w, sw * (1 - COVER_MAX_STRETCH))
        if sh > h:
            sh = max(h, sh * (1 - COVER_MAX_STRETCH))
        scaled = pm.scaled(
            int(round(sw * dpr)), int(round(sh * dpr)),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(dpr)
        if len(_SCALE_CACHE) > 60:
            _SCALE_CACHE.clear()
        cached = _SCALE_CACHE[key] = scaled
    scaled = cached
    dw, dh = scaled.width() / dpr, scaled.height() / dpr
    x = (w - dw) / 2
    y = (h - dh) * COVER_FOCUS_Y
    p.save()
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    p.drawPixmap(QPointF(x, y), scaled)
    p.restore()


# ----------------------------------------------------------------------------
# User profile photos  (greengrow/avatars/<username>.png)
# ----------------------------------------------------------------------------
AVATARS_DIR = Path(__file__).resolve().parents[2] / "avatars"
_AVATAR_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def find_avatar_file(username: str) -> Path | None:
    for ext in _AVATAR_EXTS:
        f = AVATARS_DIR / f"{username}{ext}"
        if f.is_file():
            return f
    return None


def save_avatar(username: str, source: str) -> bool:
    """Crop the chosen picture to a square, store it as avatars/<username>.png."""
    pm = QPixmap(source)
    if pm.isNull():
        return False
    side = min(pm.width(), pm.height())
    square = pm.copy((pm.width() - side) // 2, (pm.height() - side) // 2, side, side)
    square = square.scaled(256, 256, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    AVATARS_DIR.mkdir(parents=True, exist_ok=True)
    for ext in _AVATAR_EXTS:  # remove an older picture in another format
        old = AVATARS_DIR / f"{username}{ext}"
        if old.is_file():
            old.unlink()
    return square.save(str(AVATARS_DIR / f"{username}.png"), "PNG")


def make_photo_avatar(pm: QPixmap, size: int) -> QPixmap:
    """Circular, centre-cropped profile photo with a white ring."""
    dpr = _icon_dpr()
    out = QPixmap(int(size * dpr), int(size * dpr))
    out.setDevicePixelRatio(dpr)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath()
    clip.addEllipse(1, 1, size - 2, size - 2)
    p.setClipPath(clip)
    draw_cover(p, pm, size, size)
    p.setClipping(False)
    p.setPen(QPen(QColor("#FFFFFF"), 2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawEllipse(1, 1, size - 2, size - 2)
    p.end()
    return out


def avatar_for_user(user, size: int = 34) -> QPixmap:
    """Profile photo if the user has one, otherwise the coloured initials avatar."""
    f = find_avatar_file(getattr(user, "username", "") or "")
    if f is not None:
        pm = QPixmap(str(f))
        if not pm.isNull():
            return make_photo_avatar(pm, size)
    return make_avatar(getattr(user, "full_name", "") or "GG", size)


class CoverImageLabel(QLabel):
    """Card thumbnail: photo fills the label (centre-cropped, rounded corners, never stretched)."""

    def __init__(self, pixmap: QPixmap, height: int = 80, radius: int = 10, parent=None):
        super().__init__(parent)
        self._pm = pixmap
        self._radius = radius
        self.setFixedHeight(height)
        self.setMinimumWidth(40)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), self._radius, self._radius)
        p.setClipPath(clip)
        draw_cover(p, self._pm, self.width(), self.height())
        p.end()


_CROP_FILES = {
    "tomatoes": "tomatoes.jpg", "onions": "onions.jpg", "bell peppers": "bell_peppers.jpg",
    "cucumbers": "cucumbers.jpg", "lettuce": "lettuce.jpg", "spinach": "spinach.jpg",
}
_FIELD_FILES: dict[str, list[str]] = {}
_GREENHOUSE_FILES = {"gh-01": "greenhouse_01.jpg", "gh-02": "greenhouse_02.jpg", "gh-03": "greenhouse_03.jpg"}


class FitImageLabel(QLabel):
    """Crop-card picture: the WHOLE picture is always visible (scaled evenly, never stretched or cropped).

    The box keeps a fixed shape (width : height = ``aspect``), so every card shows its picture at the same
    proportion and a comparable size, whatever filter is active or how many cards are shown.
    Spare space (for pictures whose shape differs from the box) is filled with a plain soft tint.
    """

    MIN_H, MAX_H = 120, 240

    def __init__(self, pixmap: QPixmap, aspect: float = 1.5, radius: int = 10, parent=None,
                 min_h: int | None = None, max_h: int | None = None, max_upscale: float | None = None):
        super().__init__(parent)
        self._pm = pixmap
        self._aspect = max(0.3, aspect)
        self._radius = radius
        self._max_upscale = max_upscale     # e.g. 1.5 = never enlarge a picture past 150 % of its real pixels
        if min_h is not None:
            self.MIN_H = min_h
        if max_h is not None:
            self.MAX_H = max_h
        self._scaled: tuple | None = None   # (key, pixmap) cache so repaints stay cheap
        self.setMinimumWidth(80)
        self.setFixedHeight(150)

    def resizeEvent(self, event) -> None:
        h = int(round(max(self.MIN_H, min(self.MAX_H, self.width() / self._aspect))))
        if h != self.height():
            self.setFixedHeight(h)
        super().resizeEvent(event)

    def paintEvent(self, _event) -> None:
        w, h = self.width(), self.height()
        if w <= 0 or h <= 0 or self._pm.isNull():
            return
        dpr = max(1.0, self.devicePixelRatioF())
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), self._radius, self._radius)
        p.setClipPath(clip)
        p.fillRect(0, 0, w, h, QColor("#EEF5F0"))
        key = (w, h, dpr, self._pm.cacheKey())
        if self._scaled is None or self._scaled[0] != key:
            bw, bh = w * dpr, h * dpr
            if self._max_upscale:   # stay sharp: do not blow small pictures up beyond what they can support
                bw = min(bw, self._pm.width() * self._max_upscale)
                bh = min(bh, self._pm.height() * self._max_upscale)
            target = self._pm.size().scaled(int(round(bw)), int(round(bh)), Qt.AspectRatioMode.KeepAspectRatio)
            sc = self._pm.scaled(
                max(1, target.width()), max(1, target.height()),
                Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation,
            )
            sc.setDevicePixelRatio(dpr)
            self._scaled = (key, sc)
        sc = self._scaled[1]
        dw, dh = sc.width() / dpr, sc.height() / dpr
        p.drawPixmap(QPointF((w - dw) / 2, (h - dh) / 2), sc)
        p.end()


def crop_photo_label(name: str, slot: str | None = None) -> QLabel:
    """Picture for a card on the Crops & Varieties page (whole picture visible, consistent shape)."""
    pm = card_photo("crop", name, slot)
    if pm is None:
        pm = make_crop_artwork(name, 660, 440)   # drawn artwork, same 3:2 shape
    return FitImageLabel(pm, 1.5)


def photo_card_label(kind: str, key: str, height: int, fallback_w: int = 210, slot: str | None = None) -> QLabel:
    """Thumbnail for a card. kind = 'greenhouse' | 'field' | 'crop'. Falls back to drawn artwork.

    *slot* (see app/services/images.py) lets the user's own replacement picture take priority.
    """
    pm = card_photo(kind, key, slot)
    if pm is not None:
        return CoverImageLabel(pm, height)
    art = QLabel()
    art.setPixmap(make_crop_artwork(key, fallback_w, height) if kind == "crop"
                  else make_plot_artwork(kind, fallback_w, height))
    art.setScaledContents(True)
    art.setFixedHeight(height)
    return art


def make_plot_artwork(kind: str = "field", width: int = 210, height: int = 76) -> QPixmap:
    """Draw a scenic field or greenhouse card thumbnail."""
    pm = QPixmap(width, height)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    clip = QPainterPath()
    clip.addRoundedRect(QRectF(0, 0, width, height), 10, 10)
    p.setClipPath(clip)

    sky = QLinearGradient(0, 0, 0, height * 0.52)
    sky.setColorAt(0, QColor("#7CC4FA"))
    sky.setColorAt(1, QColor("#DFF3FF"))
    p.fillRect(0, 0, width, int(height * 0.52), sky)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 190))
    p.drawEllipse(QPointF(width * 0.25, height * 0.20), 22, 9)
    p.drawEllipse(QPointF(width * 0.72, height * 0.16), 28, 10)

    hills = QPainterPath()
    hills.moveTo(0, height * 0.50)
    hills.quadTo(width * 0.3, height * 0.30, width * 0.6, height * 0.46)
    hills.quadTo(width * 0.85, height * 0.36, width, height * 0.48)
    hills.lineTo(width, height)
    hills.lineTo(0, height)
    hills.closeSubpath()
    p.setBrush(QColor("#3EA64B"))
    p.drawPath(hills)

    ground = QLinearGradient(0, height * 0.48, 0, height)
    ground.setColorAt(0, QColor("#69CF4F"))
    ground.setColorAt(1, QColor("#197434"))
    p.fillRect(0, int(height * 0.48), width, height, ground)

    if kind == "greenhouse":
        p.setBrush(QColor(235, 250, 255, 210))
        p.setPen(QPen(QColor("#15803D"), 1.6))
        gh = QPainterPath()
        gh.moveTo(width * 0.18, height * 0.82)
        gh.lineTo(width * 0.18, height * 0.46)
        gh.lineTo(width * 0.50, height * 0.22)
        gh.lineTo(width * 0.82, height * 0.46)
        gh.lineTo(width * 0.82, height * 0.82)
        gh.closeSubpath()
        p.drawPath(gh)
        for rx in (0.34, 0.50, 0.66):
            p.drawLine(QPointF(width * rx, height * 0.35), QPointF(width * rx, height * 0.82))
        p.drawLine(QPointF(width * 0.18, height * 0.62), QPointF(width * 0.82, height * 0.62))
    else:
        # Perspective crop rows
        p.setPen(QPen(QColor("#14532D"), 1.6))
        for i in range(-3, 4):
            p.drawLine(QPointF(width * 0.50 + i * 10, height * 0.50), QPointF(width * 0.50 + i * 42, height))

    p.end()
    return pm


class ScenicBanner(QWidget):
    """Signature GreenGrow sunny sky + lush farm + glass greenhouse page header."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        tagline: str,
        icon_name: str = "leaf",
        parent=None,
    ):
        super().__init__(parent)
        self._title = title
        self._subtitle = subtitle
        self._tagline = tagline
        self._icon_name = icon_name
        # Taller strip when a real photo is used, so more of the picture is visible
        self._slot = "banner:" + title.strip().lower()
        self._photo_ratio = 0.0
        self._bg = bg = self._load_bg()
        if bg is not None and bg.width() > 0:
            self._photo_ratio = bg.height() / bg.width()
        banner_h = BANNER_COMPACT_HEIGHT if title.strip().lower() in BANNER_COMPACT_TITLES else BANNER_SECTION_HEIGHT
        self.min_h = self.max_h = banner_h
        self.setFixedHeight(banner_h)
        self.setMinimumWidth(200)

        # "Change image" button (only for users who may edit; hidden for Viewers)
        self._img_btn = QPushButton(tr("Change image"), self)
        self._img_btn.setObjectName("bannerImageBtn")
        self._img_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._img_btn.setToolTip(tr("Replace this banner picture with one from your computer"))
        self._img_btn.setStyleSheet(
            "QPushButton#bannerImageBtn { background: rgba(255,255,255,235); color: #14532D; border: 1px solid #BFE3C9;"
            " border-radius: 8px; padding: 4px 10px; font-size: 8pt; font-weight: 700; }"
            "QPushButton#bannerImageBtn:hover { background: #FFFFFF; border-color: #169B46; }"
            "QPushButton#bannerImageBtn::menu-indicator { image: none; width: 0; }"
        )
        menu = QMenu(self._img_btn)
        act_choose = menu.addAction(tr("Choose new image..."))
        act_choose.triggered.connect(lambda _checked=False: choose_and_set_image(self, self._slot))
        act_reset = menu.addAction(tr("Use default image"))
        act_reset.triggered.connect(lambda _checked=False: reset_image(self._slot))
        self._img_btn.setMenu(menu)
        self._img_btn.setVisible(can_edit_images())
        self._img_btn.adjustSize()
        IMAGE_BUS.changed.connect(self._on_image_changed)
        if self._bg is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip(tr("Click to view the full picture"))

    def _load_bg(self) -> QPixmap | None:
        return resolve_photo(self._slot, BANNER_IMAGES.get(self.title_key()))

    def title_key(self) -> str:
        return self._title.strip().lower()

    def _on_image_changed(self, slot: str) -> None:
        if slot in ("", self._slot):
            self._bg = bg = self._load_bg()
            self._photo_ratio = (bg.height() / bg.width()) if (bg is not None and bg.width() > 0) else 0.0
            self.resizeEvent(None)
            self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._bg is not None:
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        if (event.button() == Qt.MouseButton.LeftButton and self._bg is not None
                and self.rect().contains(event.position().toPoint())):
            from .detail_view import ImageViewerDialog   # imported here to avoid a circular import
            ImageViewerDialog(tr(self._title), self._bg, tr(self._subtitle), self.window()).exec()

    def _place_button(self) -> None:
        if not hasattr(self, "_img_btn"):
            return
        self._img_btn.adjustSize()
        self._img_btn.move(max(0, self.width() - self._img_btn.width() - 12), 10)
        self._img_btn.raise_()

    def resizeEvent(self, event) -> None:
        # Make the banner as tall as the whole picture needs (within limits), so the picture is never cropped
        if self._photo_ratio:
            h = int(max(self.min_h, min(self.max_h, self.width() * self._photo_ratio)))
            if h != self.height():
                self.setFixedHeight(h)
        self._place_button()
        if event is not None:
            super().resizeEvent(event)

    def set_content(self, title: str, subtitle: str, tagline: str, icon_name: str = "leaf") -> None:
        self._title = title
        self._subtitle = subtitle
        self._tagline = tagline
        self._icon_name = icon_name
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), 14, 14)
        p.setClipPath(clip)

        bg = self._bg
        if bg is not None:
            draw_cover(p, bg, w, h)
        else:
            # Sunny blue sky gradient
            sky = QLinearGradient(0, 0, 0, h)
            sky.setColorAt(0.0, QColor("#D5EEFF"))
            sky.setColorAt(0.55, QColor("#F3FAFF"))
            sky.setColorAt(0.78, QColor("#E4F6E6"))
            sky.setColorAt(1.0, QColor("#4CB944"))
            p.fillRect(0, 0, w, h, sky)

            # Fluffy white clouds
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 200))
            for cx, cy, rx, ry in ((w * 0.38, 16, 48, 14), (w * 0.43, 22, 36, 12), (w * 0.72, 15, 58, 15), (w * 0.85, 22, 44, 12)):
                p.drawEllipse(QPointF(cx, cy), rx, ry)

            # Distant rolling green hills
            hills = QPainterPath()
            hills.moveTo(0, h * 0.74)
            hills.cubicTo(w * 0.25, h * 0.62, w * 0.48, h * 0.76, w * 0.68, h * 0.60)
            hills.cubicTo(w * 0.82, h * 0.50, w * 0.92, h * 0.64, w, h * 0.58)
            hills.lineTo(w, h)
            hills.lineTo(0, h)
            hills.closeSubpath()
            p.setBrush(QColor("#78CE63"))
            p.drawPath(hills)

            # Lush foreground crop strip
            fg = QLinearGradient(0, h * 0.74, 0, h)
            fg.setColorAt(0, QColor("#46B849"))
            fg.setColorAt(1, QColor("#1B7D37"))
            p.fillRect(0, int(h * 0.78), w, h, fg)

            # Stylized glass greenhouse silhouette on the right
            gx, gy, gw, gh = w - 185, 22, 168, 56
            if w > 520:
                p.setBrush(QColor(232, 248, 255, 195))
                p.setPen(QPen(QColor("#1F7A4C"), 1.3))
                roof = QPainterPath()
                roof.moveTo(gx, gy + gh)
                roof.lineTo(gx, gy + gh * 0.45)
                roof.lineTo(gx + gw * 0.50, gy)
                roof.lineTo(gx + gw, gy + gh * 0.45)
                roof.lineTo(gx + gw, gy + gh)
                roof.closeSubpath()
                p.drawPath(roof)
                for i in range(1, 6):
                    lx = gx + gw * i / 6
                    p.drawLine(QPointF(lx, gy + gh * 0.30), QPointF(lx, gy + gh))
                p.drawLine(QPointF(gx, gy + gh * 0.68), QPointF(gx + gw, gy + gh * 0.68))


        if bg is not None:
            self._paint_photo_text(p, w, h)
            return

        # Subtle white mist on left so title is crystal clear
        fade = QLinearGradient(0, 0, w * 0.52, 0)
        fade.setColorAt(0.0, QColor(255, 255, 255, 215))
        fade.setColorAt(0.7, QColor(255, 255, 255, 130))
        fade.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(0, 0, int(w * 0.55), int(h * 0.80), fade)

        # Left icon + Title + Subtitle
        pm = make_pixmap(self._icon_name, 42, "#169B46")
        p.drawPixmap(18, 16, pm)

        p.setPen(QColor("#14532D"))
        p.setFont(QFont("Segoe UI", 16, QFont.Weight.ExtraBold))
        p.drawText(QRectF(72, 12, w * 0.52, 32), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, tr(self._title))

        p.setPen(QColor("#36503F"))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.Medium))
        p.drawText(QRectF(73, 44, w * 0.52, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, tr(self._subtitle))

        # Motivational italic tagline + curved green underline swoosh
        if w > 660 and self._tagline:
            tx = w - 410
            p.setPen(QColor("#144B27"))
            f = QFont("Georgia", 12)
            f.setItalic(True)
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(tx, 12, 220, 44), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, tr(self._tagline))
            swoosh = QPainterPath()
            swoosh.moveTo(tx + 34, 58)
            swoosh.quadTo(tx + 110, 49, tx + 186, 56)
            p.setPen(QPen(QColor("#169B46"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawPath(swoosh)

    def _outlined(self, p: QPainter, rect: QRectF, flags, text: str, font: QFont, fill: str, outline: str, r: float = 1.4) -> None:
        """Text with a thin contrasting outline: readable on any photo, no overlay needed."""
        p.setFont(font)
        p.setPen(QColor(outline))
        for dx, dy in ((-r, 0), (r, 0), (0, -r), (0, r), (-r, -r), (r, r), (-r, r), (r, -r)):
            p.drawText(rect.translated(dx, dy), flags, text)
        p.setPen(QColor(fill))
        p.drawText(rect, flags, text)

    def _paint_photo_text(self, p: QPainter, w: int, h: int) -> None:
        """Title, subtitle, icon and tagline drawn straight on the photo (no white panels)."""
        if BANNER_TEXT_MODE == "white":
            title_fill, sub_fill, tag_fill, outline = "#FFFFFF", "#F1FFF5", "#FFFFFF", "#0B2C16"
        else:
            title_fill, sub_fill, tag_fill, outline = "#14532D", "#1B3A27", "#14532D", "#FFFFFF"

        # Clean round icon badge
        badge = 54
        by = (h - badge) // 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 235))
        p.drawEllipse(QRectF(20, by, badge, badge))
        p.drawPixmap(20 + (badge - 32) // 2, by + (badge - 32) // 2, make_pixmap(self._icon_name, 32, "#169B46"))

        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        self._outlined(p, QRectF(90, by - 4, w * 0.55, 32), left, tr(self._title),
                       QFont("Segoe UI", 17, QFont.Weight.ExtraBold), title_fill, outline)
        self._outlined(p, QRectF(91, by + 28, w * 0.58, 24), left, tr(self._subtitle),
                       QFont("Segoe UI", 10, QFont.Weight.DemiBold), sub_fill, outline, 1.2)

        # Tagline: bottom-right corner, right aligned
        if w > 760 and self._tagline:
            f = QFont("Georgia", 12)
            f.setItalic(True)
            f.setBold(True)
            self._outlined(p, QRectF(w - 270, h - 62, 250, 48),
                           Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
                           tr(self._tagline), f, tag_fill, outline)



class PromoCard(QFrame):
    """Bottom-left sidebar picture (assets/images/farm.jpg); drawn green card if the file is missing."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._photo = resolve_photo("promo", PROMO_IMAGE)
        self.setFixedHeight(130 if self._photo is not None else 106)
        if self._photo is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip(tr("Click to view the full picture"))
        IMAGE_BUS.changed.connect(self._on_image_changed)
        if self._photo is not None:
            return
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(2)
        top = QHBoxLayout()
        leaf = QLabel()
        leaf.setPixmap(make_pixmap("leaf", 26, "#FFFFFF"))
        leaf.setStyleSheet("background: transparent;")
        title = QLabel("<b>Grow Smarter,<br>Farm Better</b>")
        title.setStyleSheet("color: #FFFFFF; font-size: 9.5pt; background: transparent;")
        top.addWidget(leaf)
        top.addWidget(title, 1)
        sub = QLabel("A Sustainable Tomorrow")
        sub.setStyleSheet("color: #DDF7E4; font-size: 7.5pt; background: transparent;")
        lay.addLayout(top)
        lay.addWidget(sub)
        lay.addStretch()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._photo is not None:
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        if (event.button() == Qt.MouseButton.LeftButton and self._photo is not None
                and self.rect().contains(event.position().toPoint())):
            from .detail_view import ImageViewerDialog
            ImageViewerDialog("GreenGrow", self._photo, tr("Grow Smarter, Farm Better"), self.window()).exec()

    def _on_image_changed(self, slot: str) -> None:
        if slot in ("", "promo"):
            pm = resolve_photo("promo", PROMO_IMAGE)
            if pm is not None:
                self._photo = pm
                self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), 12, 12)
        p.setClipPath(clip)
        if self._photo is not None:
            draw_cover(p, self._photo, w, h)
            return
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, QColor("#15803D"))
        grad.setColorAt(0.68, QColor("#1DA64D"))
        grad.setColorAt(1.0, QColor("#0F4A23"))
        p.fillRect(0, 0, w, h, grad)
        # Soil & glowing sprouts at bottom
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#3E2715"))
        p.drawRect(QRectF(0, h - 18, w, 18))
        p.setPen(QPen(QColor("#86EFAC"), 2))
        for sx in (w * 0.22, w * 0.48, w * 0.74):
            p.drawLine(QPointF(sx, h - 14), QPointF(sx, h - 30))
            p.setBrush(QColor("#A3E635"))
            p.drawEllipse(QPointF(sx - 6, h - 30), 6, 3.5)
            p.drawEllipse(QPointF(sx + 6, h - 30), 6, 3.5)


def set_banner_height(banner, min_h: int, max_h: int) -> None:
    """Limit how tall a ScenicBanner may grow (used by the Dashboard so it fits the screen)."""
    banner.min_h, banner.max_h = min_h, max_h
    banner.setFixedHeight(min_h)


class PageHeader(QWidget):
    """Module title + subtitle without the large banner picture (only the Dashboard keeps its banner)."""

    def __init__(self, title: str, subtitle: str = "", tagline: str = "", icon_name: str = "leaf", parent=None):
        super().__init__(parent)
        self._title, self._subtitle = title, subtitle
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(2)
        self.title_lbl = QLabel(tr(title))
        self.title_lbl.setStyleSheet("font-size: 18pt; font-weight: 800; color: #14532D; background: transparent;")
        lay.addWidget(self.title_lbl)
        if subtitle:
            self.sub_lbl = QLabel(tr(subtitle))
            self.sub_lbl.setObjectName("muted")
            self.sub_lbl.setWordWrap(True)
            lay.addWidget(self.sub_lbl)

    def set_content(self, title: str, subtitle: str, tagline: str = "", icon_name: str = "leaf") -> None:
        self.title_lbl.setText(tr(title))
        if hasattr(self, "sub_lbl"):
            self.sub_lbl.setText(tr(subtitle))
