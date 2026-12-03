"""Instant on-screen notification (toast) shown in the corner of the main window."""
from __future__ import annotations

import html

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtWidgets import QFrame, QLabel, QVBoxLayout

from ..services.audit import describe, severity


class NotificationToast(QFrame):
    """Child widget of the main window; shows the latest few events (who, what, exact time) for ~8 s."""

    MAX_LINES = 3
    SHOW_MS = 8000

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self._style("#169B46")
        self.setFixedWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(4)
        self.title = QLabel("<b style='color:#14532D;'>Notification</b>")
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.body.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.title)
        lay.addWidget(self.body)
        self._lines: list[str] = []
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def _style(self, colour: str) -> None:
        self.setStyleSheet(
            f"QFrame#toast {{ background: #FFFFFF; border: 1px solid #BFD9C8; border-left: 5px solid {colour};"
            " border-radius: 10px; }"
            "QFrame#toast QLabel { background: transparent; border: none; }"
        )

    def push(self, entry: dict) -> None:
        head, details, when = describe(entry)
        important = severity(entry) == "important"
        colour = "#B42318" if important else "#169B46"
        line = (f"<b style='color:#1B2D21;'>{html.escape(head)}</b>"
                + (f"<br><span style='color:#3A4F42;'>{html.escape(details[:160])}</span>" if details else "")
                + f"<br><span style='color:#647569;font-size:8pt;'>{when}</span>")
        self._lines = (self._lines + [line])[-self.MAX_LINES:]
        self._style(colour)
        self.body.setText("<hr>".join(self._lines))
        self.title.setText(f"<b style='color:{colour};'>{'Important activity' if important else 'New activity'}</b>")
        self.adjustSize()
        par = self.parentWidget()
        if par is not None:
            self.move(max(8, par.width() - self.width() - 22), max(8, par.height() - self.height() - 44 - 70))
        self.show()
        self.raise_()
        self._timer.start(self.SHOW_MS)
