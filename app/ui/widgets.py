"""Reusable GreenGrow UI components: StatCard, Panel, StatusBadge, ToggleSwitch, ProgressRow."""
from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .icons import make_pixmap

TONE_ICON_COLORS = {
    "green": "#FFFFFF",
    "emerald": "#FFFFFF",
    "peach": "#E67E22",
    "mint": "#169B46",
    "blue": "#2563EB",
    "pink": "#DC2626",
    "lime": "#4D7C0F",
    "purple": "#7C3AED",
    "ocean": "#1E3A8A",
}

# Icon-badge background behind the StatCard icon (white glass on gradients, frosted white on pastels)
TONE_BADGE_BG = {"green": "rgba(255,255,255,0.22)", "emerald": "rgba(255,255,255,0.22)",
                 "ocean": "#FBBF24"}        # golden badge: the complement of the blue card
DEFAULT_BADGE_BG = "rgba(255,255,255,0.78)"

# Drop-shadow colour (r, g, b) per tone; every other card keeps the original green-tinted shadow
TONE_SHADOW = {"ocean": (30, 64, 175)}


def icon_badge(name: str, color: str, bg: str, size: int = 26, glyph: int = 15) -> QLabel:
    """Small round tinted badge with a vector icon (used for list rows)."""
    lbl = QLabel()
    lbl.setFixedSize(size, size)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    lbl.setPixmap(make_pixmap(name, glyph, color))
    lbl.setStyleSheet(f"background: {bg}; border-radius: {size // 2}px;")
    return lbl


STATUS_VARIANTS = {
    "healthy": "green",
    "active": "green",
    "in stock": "green",
    "done": "green",
    "completed": "green",
    "received": "green",
    "excellent": "green",
    "normal": "green",
    "good": "blue",
    "scheduled": "blue",
    "upcoming": "blue",
    "low": "blue",
    "reserved": "blue",
    "growing": "amber",
    "preparing": "amber",
    "pending": "amber",
    "low stock": "amber",
    "on leave": "amber",
    "medium": "amber",
    "maintenance": "amber",
    "fallow": "gray",
    "cancelled": "gray",
    "at risk": "red",
    "needs attention": "red",
    "out of stock": "red",
    "expired": "red",
    "overdue": "red",
    "high": "red",
    "paid": "red",
    "admin": "purple",
    "farm manager": "green",
    "worker": "blue",
    "viewer": "gray",
}


def status_variant(text: str) -> str:
    return STATUS_VARIANTS.get((text or "").strip().lower(), "gray")


BADGE_STYLES = {
    "green": ("#DCF6E5", "#146C34"),
    "blue": ("#DDECFB", "#1C5FA6"),
    "amber": ("#FEF0D7", "#B46308"),
    "red": ("#FDE2E2", "#BD2B2B"),
    "purple": ("#EDE3FC", "#6836B8"),
    "gray": ("#E9EFEA", "#4A5B50"),
}


class StatusBadge(QLabel):
    def __init__(self, text: str, variant: str | None = None, parent=None):
        super().__init__(text, parent)
        self.setObjectName("badge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_status(text, variant)

    def set_status(self, text: str, variant: str | None = None) -> None:
        self.setText(text)
        v = variant or status_variant(text)
        bg, fg = BADGE_STYLES.get(v, BADGE_STYLES["gray"])
        self.setStyleSheet(
            f"background: {bg}; color: {fg}; border-radius: 10px; "
            "padding: 3px 9px; font-size: 8pt; font-weight: 700;"
        )


class StatCard(QFrame):
    """Pastel or emerald-gradient KPI card matching all reference screens."""

    def __init__(
        self,
        title: str,
        value: str = "0",
        subtitle: str = "",
        tone: str = "mint",
        icon_name: str = "leaf",
        compact: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("stat")
        self.setProperty("tone", tone)
        self.setMinimumHeight(78 if compact else 84)

        row = QHBoxLayout(self)
        row.setContentsMargins(8 if compact else 12, 8, 8 if compact else 12, 8)
        row.setSpacing(6 if compact else 10)

        ic_size = 18 if compact else 22
        badge = ic_size + (14 if compact else 18)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(make_pixmap(icon_name, ic_size, TONE_ICON_COLORS.get(tone, "#169B46")))
        icon_lbl.setStyleSheet(
            f"background: {TONE_BADGE_BG.get(tone, DEFAULT_BADGE_BG)}; border-radius: {badge // 3 + 3}px;"
        )
        icon_lbl.setFixedSize(badge, badge)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Soft shadow that grows on hover (animated); colour hover is handled in theme.py
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(10)
        self._shadow.setOffset(0, 2)
        self._shadow_rgb = TONE_SHADOW.get(tone, (20, 83, 45))
        self._shadow.setColor(QColor(*self._shadow_rgb, 38))
        self.setGraphicsEffect(self._shadow)
        self._hover_anim = QPropertyAnimation(self._shadow, b"blurRadius", self)
        self._hover_anim.setDuration(160)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        col = QVBoxLayout()
        col.setSpacing(1)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("statTitle")
        self.value_lbl = QLabel(value)
        self.value_lbl.setObjectName("statValueCompact" if compact else "statValue")
        self.sub_lbl = QLabel(subtitle)
        self.sub_lbl.setObjectName("statSub")
        col.addWidget(self.title_lbl)
        col.addWidget(self.value_lbl)
        col.addWidget(self.sub_lbl)

        row.addWidget(icon_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addLayout(col, 1)

    def set_values(self, value: str, subtitle: str = "") -> None:
        self.value_lbl.setText(value)
        self.sub_lbl.setText(subtitle)

    def _animate_shadow(self, end: float, alpha: int, dy: int) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._shadow.blurRadius())
        self._hover_anim.setEndValue(end)
        self._shadow.setColor(QColor(*self._shadow_rgb, alpha))
        self._shadow.setYOffset(dy)
        self._hover_anim.start()

    def enterEvent(self, event) -> None:
        self._animate_shadow(24, 70, 5)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate_shadow(10, 38, 2)
        super().leaveEvent(event)


class Panel(QFrame):
    """White rounded card container with header icon, title, and optional action link."""

    action_clicked = pyqtSignal()

    def __init__(
        self,
        title: str,
        icon_name: str | None = None,
        action_text: str | None = None,
        object_name: str = "panel",
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName(object_name)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(14, 12, 14, 12)
        self.body.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        if icon_name:
            ic = QLabel()
            ic.setPixmap(make_pixmap(icon_name, 16, "#169B46"))
            ic.setFixedSize(28, 28)
            ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
            ic.setStyleSheet("background: #E6F6EB; border-radius: 9px;")
            head.addWidget(ic)
        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("panelTitle")
        head.addWidget(self.title_lbl)
        head.addStretch()
        self.header_layout = head

        if action_text:
            self.action_btn = QPushButton(action_text)
            self.action_btn.setObjectName("linkBtn")
            self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.action_btn.clicked.connect(self.action_clicked.emit)
            head.addWidget(self.action_btn)
        else:
            self.action_btn = None

        self.body.addLayout(head)

    def clear_content(self) -> None:
        """Remove all widgets/layouts added after the header row (index 0)."""
        while self.body.count() > 1:
            item = self.body.takeAt(1)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear_layout(item.layout())

    @staticmethod
    def _clear_layout(lay) -> None:
        while lay.count():
            sub = lay.takeAt(0)
            if sub.widget():
                sub.widget().deleteLater()
            elif sub.layout():
                Panel._clear_layout(sub.layout())


class ToggleSwitch(QCheckBox):
    """Modern pill toggle switch matching the Settings -> Notifications screen."""

    def __init__(self, checked: bool = True, parent=None):
        super().__init__(parent)
        self.setChecked(checked)
        self.setFixedSize(44, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, pos) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        bg = QColor("#18A34A") if self.isChecked() else QColor("#CBD6CE")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        knob_x = w - h + 3 if self.isChecked() else 3
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(knob_x, 3, h - 6, h - 6))


class ProgressRow(QWidget):
    """Label + green progress bar + percentage (used on Workers/Farmers performance)."""

    def __init__(self, label: str, percent: int, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(8)
        lbl = QLabel(label)
        lbl.setFixedWidth(120)
        lbl.setStyleSheet("background: transparent; color: #2E4234; font-size: 8.5pt;")
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(max(0, min(100, int(percent))))
        bar.setTextVisible(False)
        val = QLabel(f"{int(percent)}%")
        val.setFixedWidth(36)
        val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        val.setStyleSheet("background: transparent; font-weight: 700; font-size: 8.5pt; color: #14532D;")
        lay.addWidget(lbl)
        lay.addWidget(bar, 1)
        lay.addWidget(val)
