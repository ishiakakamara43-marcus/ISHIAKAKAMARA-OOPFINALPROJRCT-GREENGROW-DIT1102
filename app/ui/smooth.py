"""Apple-style smooth scrolling and page transitions for GreenGrow.

- Mouse wheel: eased glide with a long, soft deceleration; quick wheel flicks build up distance
  (like macOS "momentum"), a single notch stays precise. Trackpads (pixel deltas) are applied directly.
- Grabbing the scroll bar or clicking the page stops the glide immediately (no fighting the user).
- Page change: the previous page is captured once as a picture and dissolves away over the new page.
  The new page is never wrapped in a graphics effect, so there is no flash, no re-rendering of the
  page on every frame and no blurry intermediate state.
"""
from __future__ import annotations

import math
import time

from PyQt6.QtCore import QElapsedTimer, QEasingCurve, QEvent, QObject, QPoint, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import QPainter, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QAbstractSpinBox,
    QComboBox,
    QStackedWidget,
    QWidget,
)

WHEEL_STEP_PX = 90          # pixels per mouse-wheel notch
TAU_S = 0.11                # glide time-constant: larger = softer, longer deceleration
MAX_BOOST = 2.6             # fast successive notches travel up to this much further (momentum feel)
FRAME_MS = 8                # ~120 Hz tick; motion is time-based so slower machines stay smooth
FLAG = "_gg_smooth"
PAGE_FADE_MS = 220


class _SmoothWheel(QObject):
    """Event filter on a scroll area's viewport: wheel input becomes a continuous, momentum-style glide.

    Instead of restarting a fixed easing curve on every notch (which makes the speed jump), the scroll
    position chases a target with time-based exponential smoothing. New wheel input only moves the
    target, so speed is always continuous: gentle acceleration, soft deceleration, no jumps.
    """

    def __init__(self, area: QAbstractScrollArea):
        super().__init__(area)
        self.area = area
        self.bar = area.verticalScrollBar()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(FRAME_MS)
        self.timer.timeout.connect(self._tick)
        self.clock = QElapsedTimer()
        self.pos = float(self.bar.value())
        self.target = self.pos
        self._setting = False
        self._last_wheel = 0.0
        self._streak = 0
        self.bar.sliderPressed.connect(self.stop)
        self.bar.valueChanged.connect(self._external_change)

    def stop(self) -> None:
        self.timer.stop()
        self.pos = self.target = float(self.bar.value())
        self._streak = 0

    def running(self) -> bool:
        return self.timer.isActive()

    def _external_change(self, v) -> None:
        """Keyboard, scroll-bar drag or code moved the bar: follow it instead of fighting it."""
        if not self._setting:
            self.pos = float(v)
            if not self.timer.isActive():
                self.target = self.pos

    def _tick(self) -> None:
        dt = max(0.001, min(0.05, self.clock.restart() / 1000.0))
        diff = self.target - self.pos
        if abs(diff) < 0.35:
            self.pos = self.target
            self.timer.stop()
            self._streak = 0
        else:
            self.pos += diff * (1.0 - math.exp(-dt / TAU_S))
        self._setting = True
        self.bar.setValue(int(round(self.pos)))
        self._setting = False

    def _glide_to(self, target: float) -> None:
        bar = self.bar
        self.target = max(bar.minimum(), min(bar.maximum(), target))
        if not self.timer.isActive():
            self.pos = float(bar.value())
            self.clock.start()
            self.timer.start()

    def eventFilter(self, obj, event) -> bool:
        t = event.type()
        if t in (QEvent.Type.MouseButtonPress, QEvent.Type.Hide):
            self.stop()
            return False
        if t != QEvent.Type.Wheel:
            return False
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            return False
        bar = self.bar
        if bar.maximum() <= bar.minimum():
            return False  # nothing to scroll here: let the outer page handle it

        # Trackpads already send smooth pixel deltas with their own momentum: apply them directly
        pixel = event.pixelDelta().y()
        if pixel:
            self.timer.stop()
            bar.setValue(bar.value() - pixel)
            self.pos = self.target = float(bar.value())
            event.accept()
            return True

        delta = event.angleDelta().y()
        if delta == 0:
            return False
        running = self.running()
        base = self.target if running else float(bar.value())
        # at the very top/bottom with no glide in progress: hand the wheel to the outer page
        if not running and ((delta > 0 and bar.value() <= bar.minimum())
                            or (delta < 0 and bar.value() >= bar.maximum())):
            return False
        now = time.monotonic()
        self._streak = self._streak + 1 if (now - self._last_wheel) < 0.12 else 0
        self._last_wheel = now
        boost = min(MAX_BOOST, 1.0 + 0.22 * self._streak)   # gentle acceleration on a sustained spin
        self._glide_to(base - (delta / 120.0) * WHEEL_STEP_PX * boost)
        event.accept()
        return True


class _NoWheelUnlessFocused(QObject):
    """Combo boxes / spin boxes inside a scrolling page must not steal the wheel (it makes pages jump)."""

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.Wheel and not obj.hasFocus():
            event.ignore()
            return True
        return False


_NO_WHEEL = None


def install_smooth_scrolling(root: QWidget) -> None:
    """Give every scroll area / table / list inside `root` smooth wheel scrolling (safe to call repeatedly)."""
    global _NO_WHEEL
    areas = root.findChildren(QAbstractScrollArea)
    if isinstance(root, QAbstractScrollArea):
        areas.append(root)
    for area in areas:
        if area.property(FLAG):
            continue
        area.setProperty(FLAG, True)
        if isinstance(area, QAbstractItemView):
            area.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            area.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        area.verticalScrollBar().setSingleStep(28)
        wheel = _SmoothWheel(area)
        area._gg_wheel = wheel
        area.viewport().installEventFilter(wheel)
    # inputs inside scrolling content only react to the wheel once clicked into
    if _NO_WHEEL is None:
        _NO_WHEEL = _NoWheelUnlessFocused()
    if areas:
        for w in root.findChildren(QComboBox) + root.findChildren(QAbstractSpinBox):
            if not w.property("_gg_nowheel"):
                w.setProperty("_gg_nowheel", True)
                w.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                w.installEventFilter(_NO_WHEEL)


class _AppWide(QObject):
    """Installs smooth scrolling on any scroll area the moment it is first shown (dialogs, lists, panels)."""

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Type.Show and isinstance(obj, QAbstractScrollArea):
            if not obj.property(FLAG):
                install_smooth_scrolling(obj)
        return False


def install_app_smooth_scrolling(app) -> None:
    """Call once after creating QApplication so no scrollable widget is missed."""
    if getattr(app, "_gg_smooth_all", None) is None:
        app._gg_smooth_all = _AppWide(app)
        app.installEventFilter(app._gg_smooth_all)


# --------------------------------------------------------------------------------------------------
class _Veil(QWidget):
    """Draws the previous page's picture on top of the stack and fades it out (one cheap blit per frame)."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self._pix: QPixmap | None = None
        self._opacity = 1.0
        self._shift = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(1.0)
        self.anim.setEndValue(0.0)
        self.anim.setDuration(PAGE_FADE_MS)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.anim.valueChanged.connect(self._tick)
        self.anim.finished.connect(self._done)
        self.hide()

    def start(self, pix: QPixmap) -> None:
        self.anim.stop()
        self._pix = pix
        self._opacity = 1.0
        self._shift = 0.0
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self.anim.start()

    def _tick(self, v) -> None:
        self._opacity = float(v)
        self._shift = (1.0 - self._opacity) * -6.0     # old page drifts up a few pixels while fading
        self.update()

    def _done(self) -> None:
        self._pix = None
        self.hide()

    def paintEvent(self, _event) -> None:
        if self._pix is None:
            return
        p = QPainter(self)
        p.setOpacity(max(0.0, min(1.0, self._opacity)))
        p.drawPixmap(QPoint(0, int(round(self._shift))), self._pix)
        p.end()


def switch_page(stack: QStackedWidget, index: int) -> None:
    """Show page `index` with a soft cross-dissolve (no flash, nothing re-rendered per frame)."""
    if index == stack.currentIndex() or not stack.isVisible() or stack.width() < 4:
        stack.setCurrentIndex(index)
        return
    veil = getattr(stack, "_gg_veil", None)
    if veil is None:
        veil = _Veil(stack)
        stack._gg_veil = veil
    veil.anim.stop()
    veil.hide()
    old = stack.currentWidget()
    snapshot = old.grab() if old is not None else None
    stack.setCurrentIndex(index)
    if snapshot is not None and not snapshot.isNull():
        veil.start(snapshot)


def fade_in(widget: QWidget, ms: int = PAGE_FADE_MS) -> None:
    """Kept for backwards compatibility: pages are now cross-faded by switch_page()."""
    return None
