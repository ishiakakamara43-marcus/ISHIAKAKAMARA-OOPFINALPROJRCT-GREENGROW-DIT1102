"""Activity & Audit Log window: who did what, and exactly when.

Administrators see every user's activity (filter by user, action, period; export to CSV).
Any other user sees the notifications about their own actions.
"""
from __future__ import annotations

import csv
from datetime import datetime, time as dtime, timedelta

from PyQt6.QtCore import QItemSelectionModel, Qt, QTimer
from PyQt6.QtGui import QColor, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ..services.audit import ACTIONS, severity
from .export_dialog import export_records
from .pages import write_csv

_COLORS = {"Added": "#169B46", "Edited": "#B7791F", "Deleted": "#C93636", "Login": "#2B6CB0", "Logout": "#647569",
           "Login failed": "#C93636", "Password changed": "#C2410C", "Settings changed": "#7C3AED",
           "Backup": "#0F766E", "Message sent": "#2B6CB0", "Log edited": "#B7791F", "Log deleted": "#C93636"}
_PERIODS = (("All time", None), ("Today", 0), ("Last 7 days", 7), ("Last 30 days", 30))
_HEADS = ["Date", "Time", "User", "Role", "Action", "Section", "Record", "Details"]


def _csv_safe(v) -> str:
    v = "" if v is None else str(v)
    return ("'" + v) if v[:1] in ("=", "+", "-", "@") else v      # never let a spreadsheet run a cell as a formula


class _EditEntryDialog(QDialog):
    """Edit the Record and Details text of one log entry (who / what / when are fixed)."""

    def __init__(self, row: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Edit activity")
        self.setMinimumWidth(460)
        when = row["occurred_at"]
        when_s = when.strftime("%Y-%m-%d %H:%M:%S") if hasattr(when, "strftime") else str(when)
        info = QLabel(f"<b>{row['action']}</b> by {row['actor_username']} · {when_s}"
                      f"<br><span style='color:#647569;'>Who, what and when cannot be changed.</span>")
        self.record = QLineEdit(row.get("record_label") or "")
        self.record.setMaxLength(300)
        self.details = QPlainTextEdit(row.get("details") or "")
        self.details.setMinimumHeight(110)
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow(QLabel("Record"), self.record)
        form.addRow(QLabel("Details"), self.details)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)
        lay.addWidget(info)
        lay.addLayout(form)
        lay.addWidget(buttons)


class ActivityLogDialog(QDialog):
    def __init__(self, audit_service, user, parent=None, on_refresh=None):
        super().__init__(parent)
        self.audit, self.user = audit_service, user
        self._on_refresh = on_refresh          # reloads the application's cached records (set by the caller)
        self.is_admin = user.can("view_audit")
        self.setWindowTitle("Activity & Audit Log" if self.is_admin else "My Activity Notifications")
        self.resize(1180, 640)
        self._rows: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)
        sub = ("Every important action, newest first: who did it, what changed, and the exact date and time."
               if self.is_admin else "Notifications about your own actions, newest first.")
        root.addWidget(QLabel(f"<b style='font-size:13pt;color:#14532D;'>{self.windowTitle()}</b><br>"
                              f"<span style='color:#647569;'>{sub}</span>"))

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search user, section, record or details...")
        self.search.setClearButtonEnabled(True)
        self.user_box = QComboBox()
        self.user_box.addItem("All users", "")
        self.action_box = QComboBox()
        self.action_box.addItem("All actions", "")
        for a in ACTIONS:
            self.action_box.addItem(a, a)
        self.period_box = QComboBox()
        for label, days in _PERIODS:
            self.period_box.addItem(label, days)
        refresh = QPushButton("Refresh")
        refresh.setToolTip("Reload the latest data from the database")
        self.edit_btn = QPushButton("Edit")
        self.edit_btn.setToolTip("Edit the Record / Details text of the selected activity")
        self.del_btn = QPushButton("Delete")
        self.del_btn.setObjectName("danger")
        self.del_btn.setToolTip("Permanently delete the selected activities (Ctrl+click / Shift+click to pick several, Ctrl+A for all)")
        export = QPushButton("Export")
        export.setObjectName("primary")
        export.setToolTip("Export to PDF or Word (selected activities or all)")
        bar.addWidget(self.search, 3)
        if self.is_admin:
            bar.addWidget(self.user_box)
        bar.addWidget(self.action_box)
        bar.addWidget(self.period_box)
        bar.addWidget(refresh)
        if self.is_admin:                               # only Administrators may manage log entries
            bar.addWidget(self.edit_btn)
            bar.addWidget(self.del_btn)
        bar.addWidget(export)
        root.addLayout(bar)

        self.table = QTableWidget(0, len(_HEADS))
        self.table.setHorizontalHeaderLabels(_HEADS)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setWordWrap(True)
        # A constant scrollbar keeps the table's width, so wrapped text never re-flows when rows are deleted.
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        hh.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self.table, 1)

        self.count = QLabel()
        self.count.setObjectName("muted")
        # The status text may be long ("N activities permanently deleted ..."): it must never widen the window.
        self.count.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        foot = QHBoxLayout()
        foot.addWidget(self.count, 1)
        foot.addWidget(close)
        root.addLayout(foot)

        self._fill_users()
        self.search.textChanged.connect(self.reload)
        self.user_box.currentIndexChanged.connect(self.reload)
        self.action_box.currentIndexChanged.connect(self.reload)
        self.period_box.currentIndexChanged.connect(self.reload)
        refresh.clicked.connect(lambda *_: self.manual_refresh())
        self.edit_btn.clicked.connect(lambda *_: self._edit_selected())
        self.del_btn.clicked.connect(lambda *_: self._delete_selected())
        if self.is_admin:
            self.table.doubleClicked.connect(lambda *_: self._edit_selected())
        self.table.itemSelectionChanged.connect(self._update_buttons)
        if self.is_admin:
            QShortcut(QKeySequence(QKeySequence.StandardKey.Delete), self.table, activated=self._delete_selected)
        export.clicked.connect(self._export)
        self._timer = QTimer(self)
        self._timer.setInterval(4000)
        self._timer.timeout.connect(lambda: self.reload(only_if_changed=True))
        self._timer.start()
        self.reload()
        self._update_buttons()
        self.audit.mark_all_read(self.user)           # opening the log counts as reading the notifications

    def _fill_users(self) -> None:
        current = self.user_box.currentData()
        self.user_box.blockSignals(True)
        self.user_box.clear()
        self.user_box.addItem("All users", "")
        try:
            for name in self.audit.usernames(self.user):
                self.user_box.addItem(name, name)
        except Exception:
            pass
        idx = self.user_box.findData(current or "")
        self.user_box.setCurrentIndex(max(0, idx))
        self.user_box.blockSignals(False)

    def reload(self, *_, only_if_changed: bool = False) -> bool:
        if self.is_admin:
            self._fill_users()               # picks up users who acted since the window opened
        days = self.period_box.currentData()
        since = None if days is None else datetime.combine(datetime.now().date() - timedelta(days=days), dtime.min)
        try:
            self._rows = self.audit.entries(self.user, self.search.text(), self.action_box.currentData() or "",
                                            since=since, username=self.user_box.currentData() or "")
        except Exception as exc:
            self.count.setText(f"Could not load the log: {exc}")
            return False
        signature = [(r["id"], r.get("record_label"), r.get("details")) for r in self._rows]
        if only_if_changed and signature == getattr(self, "_signature", None):
            return True                                  # nothing new: leave the table (and your selection) alone
        self._signature = signature
        keep = self._selected_ids()                      # the auto reload must not lose - or shift - your selection
        scroll = self.table.verticalScrollBar().value()
        self.table.setUpdatesEnabled(False)
        self.table.blockSignals(True)
        self.table.clearSelection()                      # selection is by row position: new rows would shift it onto
        self.table.setRowCount(len(self._rows))          # the WRONG records, so rebuild it from the record ids

        for r, row in enumerate(self._rows):
            when = row["occurred_at"]
            cells = [when.strftime("%Y-%m-%d"), when.strftime("%H:%M:%S"), row["actor_username"],
                     row.get("actor_role") or "", row["action"], row.get("entity_type") or "",
                     row.get("record_label") or "", row.get("details") or ""]
            important = severity(row) == "important"
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if c == 4:
                    item.setForeground(QColor(_COLORS.get(text, "#142B1D")))
                if important and c in (4, 6):
                    f = item.font()
                    f.setBold(True)
                    item.setFont(f)
                if c == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row["id"])
                self.table.setItem(r, c, item)
        self.table.resizeRowsToContents()
        self._freeze_columns()
        for r, row in enumerate(self._rows):
            if row["id"] in keep:
                self._select_row(r)
        self.table.blockSignals(False)
        self.table.verticalScrollBar().setValue(scroll)
        self.table.setUpdatesEnabled(True)
        self._update_buttons()
        self.count.setText(f"{len(self._rows)} log entr{'y' if len(self._rows) == 1 else 'ies'}")
        return True

    def _freeze_columns(self) -> None:
        """Fit the columns to the first list that has rows, then keep those widths: deleting rows must not move the text."""
        if getattr(self, "_cols_frozen", False) or not self._rows:
            return
        hh = self.table.horizontalHeader()
        widths = {c: hh.sectionSize(c) for c in range(6)}
        for c, w in widths.items():
            hh.setSectionResizeMode(c, QHeaderView.ResizeMode.Interactive)
            hh.resizeSection(c, w)
        self._cols_frozen = True

    # ---- refresh / selection helpers -------------------------------------------------------
    def manual_refresh(self) -> None:
        """Refresh button: reload cached records from the database, re-read the log, and say when it happened."""
        self.count.setText("Refreshing...")
        self.count.repaint()
        try:
            if self._on_refresh is not None:
                self._on_refresh()
        except Exception as exc:
            self.count.setText(f"Refresh failed: {exc}")
            return
        if self.reload():
            self.audit.mark_all_read(self.user)
            self.count.setText(f"{self.count.text()} · refreshed at {datetime.now():%H:%M:%S}")

    def _select_row(self, r: int) -> None:
        idx = self.table.model().index(r, 0)
        self.table.selectionModel().select(
            idx, QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)

    def _selected_ids(self) -> set[int]:
        ids = set()
        for idx in self.table.selectionModel().selectedRows():
            item = self.table.item(idx.row(), 0)
            if item is not None and item.data(Qt.ItemDataRole.UserRole) is not None:
                ids.add(int(item.data(Qt.ItemDataRole.UserRole)))
        return ids

    def _update_buttons(self) -> None:
        n = len(self._selected_ids())
        self.edit_btn.setEnabled(n == 1)
        self.del_btn.setEnabled(n >= 1)

    # ---- Edit / Delete (Administrators) -----------------------------------------------------
    def _edit_selected(self) -> None:
        ids = self._selected_ids()
        if len(ids) != 1:
            QMessageBox.information(self, "Edit activity", "Please select one activity to edit.")
            return
        row = next((r for r in self._rows if r["id"] in ids), None)
        if row is None:
            return
        dlg = _EditEntryDialog(row, self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            if not self.audit.update_entry(self.user, row["id"], dlg.record.text(), dlg.details.toPlainText()):
                QMessageBox.warning(self, "Edit activity", "That activity no longer exists.")
        except Exception as exc:
            QMessageBox.critical(self, "Edit failed", str(exc))
        self.reload()

    def _delete_selected(self) -> None:
        ids = self._selected_ids()
        if not ids:
            QMessageBox.information(self, "Delete activity", "Please select at least one activity first.")
            return
        what = "this activity" if len(ids) == 1 else f"these {len(ids)} activities"
        ask = QMessageBox.question(self, "Delete activity",
                                   f"Permanently delete {what}?\nThis cannot be undone (the deletion itself will be logged).")
        if ask != QMessageBox.StandardButton.Yes:
            return
        try:
            removed = self.audit.delete_entries(self.user, ids)
        except Exception as exc:
            QMessageBox.critical(self, "Delete failed", str(exc))
            self.reload()
            return
        self.table.clearSelection()
        self.reload()
        self.audit.mark_all_read(self.user)
        note = f"{removed} activit{'y' if removed == 1 else 'ies'} permanently deleted · {self.count.text()}"
        self.count.setText(note)
        self.count.setToolTip(note)

    def _export(self) -> None:
        """Export the activity log to PDF / Word (or CSV): the highlighted rows, or every listed entry."""
        ids = self._selected_ids()

        def rows_of(rows):
            out = []
            for row in rows:
                t = row["occurred_at"]
                out.append([t.strftime("%Y-%m-%d"), t.strftime("%H:%M:%S"), row["actor_username"],
                            row.get("actor_role") or "", row["action"], row.get("entity_type") or "",
                            row.get("record_label") or "", row.get("details") or ""])
            return out

        def write_log_csv(path, headers, rows):
            with open(path, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(headers)
                for r in rows:
                    w.writerow([_csv_safe(c) for c in r])

        export_records(
            self, title="Activity Log" if self.is_admin else "My Activity", headers=_HEADS,
            all_rows=rows_of(self._rows), selected_rows=rows_of([r for r in self._rows if r["id"] in ids]),
            default_name="activity_log", user=self.user, csv_writer=write_log_csv, record_title_col=4)
