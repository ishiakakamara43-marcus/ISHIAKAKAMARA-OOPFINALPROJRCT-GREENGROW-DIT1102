"""The window behind the bell: a list of alerts, and a page to open and read each one with Keep / Delete."""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..services.alert_center import Alert, AlertCenter

DELETE_STYLE = "color:#DC2626;font-weight:600;"


class _ClickLabel(QLabel):
    clicked = pyqtSignal()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class AlertsDialog(QDialog):
    def __init__(self, center: AlertCenter, parent=None, on_change=None):
        super().__init__(parent)
        self.center = center
        self.on_change = on_change or (lambda: None)
        self.goto: str | None = None          # sidebar page to open after the window closes
        self._open_key: str | None = None
        self.setWindowTitle("GreenGrow Alerts")
        self.setMinimumWidth(460)
        self.resize(520, 460)                 # fixed starting size: deleting notifications never resizes the window

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_list_page())
        self.stack.addWidget(self._build_detail_page())
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(10)
        outer.addWidget(self.stack, 1)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        outer.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignRight)
        self._rebuild()

    # ------------------------------------------------------------------ list page
    def _build_list_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        head = QHBoxLayout()
        title = QLabel("<b style='font-size:12pt;color:#14532D;'>Notifications</b>")
        self.select_all = QCheckBox("Select all")
        self.sel_btn = QPushButton("Delete selected")
        self.sel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sel_btn.setEnabled(False)
        self.sel_btn.setFixedWidth(self.sel_btn.fontMetrics().horizontalAdvance("Delete selected (99)") + 30)  # no jump as the count changes
        self.clear_btn = QPushButton("Delete all")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.setToolTip("Deletes every notification except the ones you chose to Keep")
        head.addWidget(title, 1)
        head.addWidget(self.select_all)
        head.addWidget(self.sel_btn)
        head.addWidget(self.clear_btn)
        lay.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumHeight(220)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)     # constant width: text never re-flows
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.rows = QVBoxLayout(holder)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(6)
        scroll.setWidget(holder)
        lay.addWidget(scroll, 1)

        self.boxes: dict[str, QCheckBox] = {}
        self.select_all.toggled.connect(self._toggle_all)
        self.sel_btn.clicked.connect(self._delete_selected)
        self.clear_btn.clicked.connect(self._delete_all)
        return page

    def _picked(self) -> list[str]:
        return [k for k, b in self.boxes.items() if b.isChecked()]

    def _on_pick(self) -> None:
        n = len(self._picked())
        self.sel_btn.setEnabled(n > 0)
        self.sel_btn.setText(f"Delete selected ({n})" if n else "Delete selected")
        self.select_all.blockSignals(True)
        self.select_all.setChecked(bool(self.boxes) and n == len(self.boxes))
        self.select_all.blockSignals(False)

    def _rebuild(self) -> None:
        self.boxes.clear()
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        alerts = self.center.alerts()
        if not alerts:
            empty = QLabel("Everything looks great! No urgent alerts right now.")
            empty.setStyleSheet("color:#647569;padding:16px;")
            self.rows.addWidget(empty)
        for a in alerts:
            self.rows.addWidget(self._row(a))
        self.rows.addStretch()
        self.clear_btn.setEnabled(any(not self.center.is_kept(a.key) for a in alerts))
        self.select_all.setEnabled(bool(alerts))
        self._on_pick()
        self.on_change()

    def _row(self, a: Alert) -> QFrame:
        unread, kept = self.center.is_unread(a.key), self.center.is_kept(a.key)
        row = QFrame()
        row.setObjectName("subcard")
        rl = QHBoxLayout(row)
        rl.setContentsMargins(10, 6, 8, 6)
        chk = QCheckBox()
        chk.setToolTip("Select this notification")
        chk.toggled.connect(lambda _=False: self._on_pick())
        self.boxes[a.key] = chk
        rl.addWidget(chk)
        dot = QLabel("●" if unread else " ")
        dot.setFixedWidth(12)
        dot.setToolTip("New" if unread else "")
        dot.setStyleSheet("color:#169B46;background:transparent;")
        rl.addWidget(dot)
        lbl = _ClickLabel(a.text)
        lbl.setWordWrap(True)
        lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        lbl.setToolTip("Click to open and read this notification")
        lbl.setStyleSheet("background: transparent;" + ("font-weight:700;" if unread else ""))
        lbl.clicked.connect(lambda k=a.key: self._open(k))
        rl.addWidget(lbl, 1)
        tag = QLabel("Kept" if kept else "")
        tag.setFixedWidth(46)
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tag.setStyleSheet("color:#14532D;background:#E7F5EC;border-radius:8px;padding:1px 0;font-size:8pt;"
                          if kept else "background: transparent;")
        rl.addWidget(tag)
        for text, tip, slot, style in (
            ("Open", "Open and read this notification", lambda _=False, k=a.key: self._open(k), ""),
            ("Unkeep" if kept else "Keep", "Stop keeping this notification" if kept else "Keep this notification",
             lambda _=False, k=a.key: self._toggle_keep(k), ""),
            ("Delete", "Delete this notification", lambda _=False, k=a.key: self._delete_one(k), DELETE_STYLE),
        ):
            b = QPushButton(text)
            b.setFixedWidth(62)                 # same width for Open / Keep / Unkeep / Delete in every row
            b.setToolTip(tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if style:
                b.setStyleSheet(style)
            b.clicked.connect(slot)
            rl.addWidget(b)
        return row

    def _toggle_keep(self, key: str) -> None:
        (self.center.unkeep if self.center.is_kept(key) else self.center.keep)(key)
        self._rebuild()

    def _delete_one(self, key: str) -> None:
        self.center.delete(key)
        self._rebuild()

    def _delete_selected(self) -> None:
        keys = self._picked()
        if not keys:
            return
        what = "this notification" if len(keys) == 1 else f"these {len(keys)} notifications"
        if QMessageBox.question(self, "Delete notifications", f"Permanently delete {what}?") \
                != QMessageBox.StandardButton.Yes:
            return
        self.center.delete_many(keys)
        self._rebuild()

    def _delete_all(self) -> None:
        self.center.delete_all_not_kept()
        self._rebuild()

    def _toggle_all(self, checked: bool) -> None:
        for b in self.boxes.values():
            b.blockSignals(True)
            b.setChecked(checked)
            b.blockSignals(False)
        self._on_pick()

    # ------------------------------------------------------------------ detail page
    def _build_detail_page(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        top = QHBoxLayout()
        back = QPushButton("← Back to notifications")
        back.setCursor(Qt.CursorShape.PointingHandCursor)
        back.clicked.connect(self._back)
        self.d_status = QLabel("")
        self.d_status.setStyleSheet("color:#647569;background:transparent;")
        top.addWidget(back)
        top.addStretch(1)
        top.addWidget(self.d_status)
        lay.addLayout(top)

        card = QFrame()
        card.setObjectName("subcard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(14, 12, 14, 12)
        cl.setSpacing(8)
        self.d_kind = QLabel("")
        self.d_kind.setStyleSheet("color:#14532D;background:#E7F5EC;border-radius:8px;padding:2px 10px;font-weight:700;")
        self.d_title = QLabel("")
        self.d_title.setWordWrap(True)
        self.d_title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.d_title.setStyleSheet("background: transparent;font-size:11.5pt;font-weight:700;color:#14532D;")
        cl.addWidget(self.d_kind, 0, Qt.AlignmentFlag.AlignLeft)
        cl.addWidget(self.d_title)
        self.d_grid = QGridLayout()
        self.d_grid.setHorizontalSpacing(14)
        self.d_grid.setVerticalSpacing(6)
        self.d_grid.setColumnStretch(1, 1)
        cl.addLayout(self.d_grid)
        lay.addWidget(card)
        lay.addStretch(1)

        actions = QHBoxLayout()
        self.d_keep = QPushButton("Keep")
        self.d_keep.setFixedWidth(72)           # "Keep" and "Unkeep" take the same room
        self.d_keep.setCursor(Qt.CursorShape.PointingHandCursor)
        self.d_keep.clicked.connect(self._detail_keep)
        self.d_delete = QPushButton("Delete")
        self.d_delete.setCursor(Qt.CursorShape.PointingHandCursor)
        self.d_delete.setStyleSheet(DELETE_STYLE)
        self.d_delete.clicked.connect(self._detail_delete)
        self.d_go = QPushButton("")
        self.d_go.setObjectName("primary")
        self.d_go.setCursor(Qt.CursorShape.PointingHandCursor)
        self.d_go.clicked.connect(self._detail_go)
        actions.addWidget(self.d_keep)
        actions.addWidget(self.d_delete)
        actions.addStretch(1)
        actions.addWidget(self.d_go)
        lay.addLayout(actions)
        return page

    def _find(self, key: str) -> Alert | None:
        return next((a for a in self.center.alerts() if a.key == key), None)

    def _open(self, key: str) -> None:
        alert = self._find(key)
        if alert is None:                       # it was resolved or removed meanwhile
            self._rebuild()
            return
        self.center.mark_read(key)
        self._open_key = key
        self.d_kind.setText(alert.kind)
        self.d_title.setText(alert.text)
        while self.d_grid.count():
            item = self.d_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for r, (name, value) in enumerate(alert.details):
            n = QLabel(name)
            n.setStyleSheet("color:#647569;background:transparent;")
            v = QLabel(value)
            v.setWordWrap(True)
            v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            v.setStyleSheet("background: transparent;font-weight:600;")
            self.d_grid.addWidget(n, r, 0, Qt.AlignmentFlag.AlignTop)
            self.d_grid.addWidget(v, r, 1)
        self.d_go.setText(f"Go to {alert.module}")
        self._sync_detail()
        self.stack.setCurrentIndex(1)
        self.on_change()

    def _sync_detail(self) -> None:
        kept = self._open_key is not None and self.center.is_kept(self._open_key)
        self.d_keep.setText("Unkeep" if kept else "Keep")
        self.d_keep.setToolTip("Stop keeping this notification" if kept else "Keep this notification in your list")
        self.d_status.setText("Kept" if kept else "Read")

    def _detail_keep(self) -> None:
        if self._open_key:
            (self.center.unkeep if self.center.is_kept(self._open_key) else self.center.keep)(self._open_key)
            self._sync_detail()

    def _detail_delete(self) -> None:
        if self._open_key:
            self.center.delete(self._open_key)
        self._back()

    def _detail_go(self) -> None:
        alert = self._find(self._open_key) if self._open_key else None
        if alert is not None:
            self.goto = alert.module
        self.accept()

    def _back(self) -> None:
        self._open_key = None
        self.stack.setCurrentIndex(0)
        self._rebuild()

    def reject(self) -> None:
        if self.stack.currentIndex() == 1:      # Esc inside a notification goes back to the list first
            self._back()
        else:
            super().reject()
