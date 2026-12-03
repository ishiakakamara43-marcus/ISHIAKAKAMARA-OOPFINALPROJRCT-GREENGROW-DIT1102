"""GreenGrow AI chatbox: a floating launcher button (bottom-right) that opens a chat panel.

It is an overlay on top of the main window's content, so no existing page, layout, size or style is touched.
Questions are answered by app/services/ai_assistant.py from the real PostgreSQL records.
"""
from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QShortcut
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..services.ai_assistant import AIConfig, AssistantError, AssistantService
from ..services.settings import SettingsService

GREEN = "#169B46"
DARK_GREEN = "#14532D"
BORDER = "#DCE8DF"

SUGGESTIONS = (
    "Summarise overall farm performance",
    "What was our total revenue and profit?",
    "Which tasks are overdue?",
    "How are the crops performing?",
    "Which workers were most productive?",
)


def _chat_pixmap(size: int, color: str = "#FFFFFF") -> QPixmap:
    """A speech bubble with a small sparkle, drawn in code (no image file needed)."""
    ratio = 2
    pm = QPixmap(size * ratio, size * ratio)
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = float(size)
    path = QPainterPath()
    path.addRoundedRect(QRectF(s * 0.12, s * 0.14, s * 0.76, s * 0.55), s * 0.16, s * 0.16)
    tail = QPainterPath()
    tail.moveTo(s * 0.30, s * 0.66)
    tail.lineTo(s * 0.28, s * 0.88)
    tail.lineTo(s * 0.52, s * 0.69)
    tail.closeSubpath()
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawPath(path.united(tail))
    p.setBrush(QColor(GREEN))                                    # sparkle cut-out
    c = QPointF(s * 0.50, s * 0.415)
    r, w = s * 0.17, s * 0.045
    star = QPainterPath()
    star.moveTo(c.x(), c.y() - r)
    star.quadTo(c.x() + w, c.y() - w, c.x() + r, c.y())
    star.quadTo(c.x() + w, c.y() + w, c.x(), c.y() + r)
    star.quadTo(c.x() - w, c.y() + w, c.x() - r, c.y())
    star.quadTo(c.x() - w, c.y() - w, c.x(), c.y() - r)
    p.drawPath(star)
    p.end()
    return pm


def _close_pixmap(size: int) -> QPixmap:
    ratio = 2
    pm = QPixmap(size * ratio, size * ratio)
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("#FFFFFF"), 1.8)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    m = size * 0.30
    p.drawLine(QPointF(m, m), QPointF(size - m, size - m))
    p.drawLine(QPointF(size - m, m), QPointF(m, size - m))
    p.end()
    return pm


class _Launcher(QPushButton):
    SIZE = 56

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Ask the GreenGrow Assistant")
        self.setAccessibleName("Open GreenGrow Assistant chat")
        self.setIcon(QIcon(_chat_pixmap(30)))
        self.setIconSize(QSize(30, 30))
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setStyleSheet(
            "QPushButton { border: none; border-radius: 28px; "
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #14532D, stop:1 #22B854); }"
            "QPushButton:hover { background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #117D38, stop:1 #2AC95E); }"
            "QPushButton:pressed { background: #14532D; }")


class _Bubble(QFrame):
    """One chat message."""

    def __init__(self, text: str, mine: bool, error: bool = False):
        super().__init__()
        self.setObjectName("bubbleRow")
        self.setStyleSheet("QFrame#bubbleRow { background: transparent; border: none; }")
        label = QLabel()
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        label.setTextFormat(Qt.TextFormat.PlainText if (mine or error) else Qt.TextFormat.MarkdownText)
        label.setText(text)
        label.setMaximumWidth(300)
        label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        if mine:
            label.setStyleSheet(f"background: {GREEN}; color: #FFFFFF; border-radius: 14px; padding: 9px 13px;")
        elif error:
            label.setStyleSheet("background: #FDECEC; color: #9B2C2C; border: 1px solid #F3C4C4; "
                                "border-radius: 14px; padding: 9px 13px;")
        else:
            label.setStyleSheet(f"background: #FFFFFF; color: #1F2E24; border: 1px solid {BORDER}; "
                                "border-radius: 14px; padding: 9px 13px;")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        if mine:
            row.addStretch(1)
            row.addWidget(label)
        else:
            row.addWidget(label)
            row.addStretch(1)


class _AskThread(QThread):
    done = pyqtSignal(str, str)          # (answer, error)

    def __init__(self, service: AssistantService, question: str, history: list[dict], parent=None):
        super().__init__(parent)
        self._service, self._question, self._history = service, question, history

    def run(self) -> None:
        try:
            self.done.emit(self._service.ask(self._question, self._history), "")
        except AssistantError as exc:
            self.done.emit("", str(exc))
        except Exception:
            self.done.emit("", "Something went wrong while preparing the answer. Please try again.")


class _Panel(QFrame):
    W, H = 400, 580

    def __init__(self, parent: QWidget, service: AssistantService, on_close):
        super().__init__(parent)
        self.setObjectName("chatPanel")
        self._service = service
        self._history: list[dict] = []
        self._thread: _AskThread | None = None
        self._started = False
        self.setStyleSheet(
            f"QFrame#chatPanel {{ background: #F3F8F4; border: 1px solid {BORDER}; border-radius: 16px; }}")

        # ---- header
        header = QFrame()
        header.setObjectName("chatHeader")
        header.setStyleSheet(
            "QFrame#chatHeader { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #14532D, stop:1 #169B46); "
            "border-top-left-radius: 15px; border-top-right-radius: 15px; border-bottom-left-radius: 0; "
            "border-bottom-right-radius: 0; border: none; }")
        icon = QLabel()
        icon.setPixmap(_chat_pixmap(26))
        icon.setStyleSheet("background: transparent;")
        title = QLabel("<b style='color:#FFFFFF;font-size:11.5pt;'>GreenGrow Assistant</b><br>"
                       "<span style='color:#DDF7E4;font-size:8pt;'>Answers from your farm records</span>")
        title.setStyleSheet("background: transparent;")
        pill = ("QPushButton { background: rgba(255,255,255,0.18); color: #FFFFFF; border: none; border-radius: 12px; "
                "padding: 4px 10px; font-size: 8.5pt; } QPushButton:hover { background: rgba(255,255,255,0.30); }")
        self.new_btn = QPushButton("New chat")
        self.new_btn.setStyleSheet(pill)
        self.new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_btn.setToolTip("Clear this conversation")
        self.new_btn.clicked.connect(self.reset)
        close = QPushButton()
        close.setIcon(QIcon(_close_pixmap(16)))
        close.setIconSize(QSize(16, 16))
        close.setFixedSize(26, 26)
        close.setStyleSheet("QPushButton { background: rgba(255,255,255,0.18); border: none; border-radius: 13px; }"
                            "QPushButton:hover { background: rgba(255,255,255,0.30); }")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setToolTip("Close")
        close.setAccessibleName("Close assistant")
        close.clicked.connect(on_close)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(14, 11, 12, 11)
        hl.setSpacing(9)
        hl.addWidget(icon)
        hl.addWidget(title, 1)
        hl.addWidget(self.new_btn)
        hl.addWidget(close)

        # ---- conversation
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.holder = QWidget()
        self.holder.setStyleSheet("background: transparent;")
        self.feed = QVBoxLayout(self.holder)
        self.feed.setContentsMargins(14, 14, 14, 8)
        self.feed.setSpacing(10)
        self.scroll.setWidget(self.holder)
        self.scroll.verticalScrollBar().rangeChanged.connect(
            lambda _lo, hi: self.scroll.verticalScrollBar().setValue(hi))

        self.status = QLabel("")
        self.status.setStyleSheet(f"color: {DARK_GREEN}; background: transparent; padding: 0 16px 4px 16px; font-size: 8.5pt;")
        self.status.hide()

        # ---- input
        self.input = QLineEdit()
        self.input.setPlaceholderText("Ask about revenue, crops, tasks, workers...")
        self.input.setAccessibleName("Message to GreenGrow Assistant")
        self.input.setStyleSheet(
            "QLineEdit { background: #FFFFFF; border: 1px solid #D5E4DA; border-radius: 17px; padding: 7px 14px; "
            "min-height: 22px; } QLineEdit:focus { border: 2px solid #169B46; padding: 6px 13px; }")
        self.input.returnPressed.connect(self.send)
        self.send_btn = QPushButton("Send")
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setStyleSheet(
            "QPushButton { background: #169B46; color: #FFFFFF; border: none; border-radius: 17px; padding: 8px 18px; "
            "font-weight: 700; } QPushButton:hover { background: #117D38; } "
            "QPushButton:disabled { background: #A9CDB5; color: #FFFFFF; }")
        self.send_btn.clicked.connect(self.send)
        bar = QFrame()
        bar.setStyleSheet(f"QFrame {{ background: #FFFFFF; border: none; border-top: 1px solid {BORDER}; }}")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(12, 10, 12, 6)
        bl.setSpacing(8)
        bl.addWidget(self.input, 1)
        bl.addWidget(self.send_btn)
        note = QLabel("Answers come from your database. Please verify important decisions.")
        note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        note.setStyleSheet("color: #647569; background: #FFFFFF; font-size: 7.5pt; padding: 0 0 8px 0; "
                           "border-bottom-left-radius: 15px; border-bottom-right-radius: 15px;")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(0)
        lay.addWidget(header)
        lay.addWidget(self.scroll, 1)
        lay.addWidget(self.status)
        lay.addWidget(bar)
        lay.addWidget(note)
        self.reset()

    # ---- conversation handling
    def _clear_feed(self) -> None:
        while self.feed.count():
            item = self.feed.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def reset(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            return
        self._history.clear()
        self._started = False
        self._clear_feed()
        self.feed.addWidget(_Bubble(
            "Hello! I can answer questions about your farm using the records in your database: daily activities, "
            "revenue, crop performance, farmers, workers, tasks and overall farm performance.", mine=False))
        hint = QLabel("Try one of these:")
        hint.setStyleSheet("color: #647569; background: transparent; font-size: 8.5pt; padding-top: 2px;")
        self.feed.addWidget(hint)
        for text in SUGGESTIONS:
            chip = QPushButton(text)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setStyleSheet(
                f"QPushButton {{ background: #FFFFFF; color: {DARK_GREEN}; border: 1px solid #BFD9C8; border-radius: 15px; "
                "padding: 7px 12px; text-align: left; } QPushButton:hover { background: #E7F5EC; border-color: #169B46; }")
            chip.clicked.connect(lambda _=False, t=text: self.send(t))
            self.feed.addWidget(chip, 0, Qt.AlignmentFlag.AlignLeft)
        self.feed.addStretch(1)
        self.input.setFocus()

    def _add(self, bubble: _Bubble) -> None:
        stretch = self.feed.takeAt(self.feed.count() - 1) if self.feed.count() and self.feed.itemAt(
            self.feed.count() - 1).spacerItem() else None
        self.feed.addWidget(bubble)
        if stretch is not None:
            self.feed.addStretch(1)

    def _busy(self, busy: bool) -> None:
        self.input.setEnabled(not busy)
        self.send_btn.setEnabled(not busy)
        self.new_btn.setEnabled(not busy)
        self.status.setText("Analysing farm records..." if busy else "")
        self.status.setVisible(busy)
        if not busy:
            self.input.setFocus()

    def send(self, text: str | bool = "") -> None:
        question = (text if isinstance(text, str) and text else self.input.text()).strip()
        if not question or (self._thread is not None and self._thread.isRunning()):
            return
        if not self._started:
            self._started = True
            self._clear_feed()
            self.feed.addStretch(1)
        self.input.clear()
        self._add(_Bubble(question, mine=True))
        self._busy(True)
        self._thread = _AskThread(self._service, question, list(self._history), self)
        self._thread.done.connect(lambda answer, err, q=question: self._on_done(q, answer, err))
        self._thread.start()

    def _on_done(self, question: str, answer: str, error: str) -> None:
        if error:
            self._add(_Bubble(error, mine=False, error=True))
        else:
            self._history += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
            self._add(_Bubble(answer, mine=False))
        self._busy(False)
        self._thread = None


class ChatAssistant(QObject):
    """Adds the launcher and panel on top of *host* (the main window's central widget)."""

    MARGIN_RIGHT = 28
    MARGIN_BOTTOM = 22

    def __init__(self, host: QWidget, store, user):
        super().__init__(host)
        self.host = host
        settings = SettingsService(store)
        service = AssistantService(
            store.db.config, farm_name=settings.get("farm_name"), currency=settings.currency_symbol(),
            user_name=user.full_name, user_role=user.user_role, config=AIConfig.load())
        self.launcher = _Launcher(host)
        self.panel = _Panel(host, service, self.close_panel)
        self.panel.hide()
        self.launcher.clicked.connect(self.toggle)
        host.installEventFilter(self)
        self._shortcut = QShortcut(QKeySequence("Ctrl+Shift+A"), host.window())
        self._shortcut.activated.connect(self.toggle)
        self._place()
        self.launcher.show()
        self.launcher.raise_()

    def toggle(self) -> None:
        self.close_panel() if self.panel.isVisible() else self.open_panel()

    def open_panel(self) -> None:
        self._place()
        self.panel.show()
        self.panel.raise_()
        self.launcher.raise_()
        self.panel.input.setFocus()

    def close_panel(self) -> None:
        self.panel.hide()

    def _place(self) -> None:
        w, h = self.host.width(), self.host.height()
        lw = _Launcher.SIZE
        self.launcher.move(w - lw - self.MARGIN_RIGHT, h - lw - self.MARGIN_BOTTOM)
        pw = max(300, min(_Panel.W, w - 2 * self.MARGIN_RIGHT))
        ph = max(320, min(_Panel.H, h - lw - self.MARGIN_BOTTOM - 24 - 12))
        self.panel.setGeometry(w - pw - self.MARGIN_RIGHT, h - lw - self.MARGIN_BOTTOM - 10 - ph, pw, ph)

    def eventFilter(self, obj, event):  # noqa: N802 (Qt API)
        if obj is self.host and event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self._place()
            self.launcher.raise_()
        return False
