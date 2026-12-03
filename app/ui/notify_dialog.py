"""Notify Workers / Notify Farmers: pick one person or everyone, choose Email or WhatsApp, edit the message, Send.

Messages are really delivered (SMTP e-mail / WhatsApp Cloud API, see app/services/messaging.py). Sending runs in a
background thread so the window never freezes, and every recipient gets a clear Sent / Failed line.
"""
from __future__ import annotations

from PyQt6.QtCore import QRectF, QSize, QThread, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QApplication,
    QDialog,
    QDialogButtonBox,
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

from ..services import message_queue as mq
from ..services import messaging as msg


class _SendThread(QThread):
    """Delivers the messages that were just saved in the queue, on its own database connection."""
    progress = pyqtSignal(int, int, object)   # done, total, mq.Outcome
    finished_ok = pyqtSignal(list)
    failed = pyqtSignal(str)

    def __init__(self, db, ids, cfg, parent=None):
        super().__init__(parent)
        self._db, self._ids, self._cfg = db, list(ids), cfg

    def run(self) -> None:
        worker = None
        try:
            worker = mq.open_worker_db(self._db)
            outcomes = mq.MessageQueue(worker).process(self._cfg, self._ids,
                                                       progress=lambda i, n, o: self.progress.emit(i, n, o))
        except Exception as exc:  # never let a network surprise crash the application
            self.failed.emit(f"Sending stopped unexpectedly: {exc}\nYour message is saved and will be retried automatically.")
        else:
            self.finished_ok.emit(outcomes)
        finally:
            if worker is not None:
                try:
                    worker.close()
                except Exception:
                    pass


class _TickOption(QAbstractButton):
    """A choice drawn as a rounded box with a check mark when selected (used for Email / WhatsApp).

    Put two of them in an exclusive QButtonGroup: exactly one is always ticked and clicking the ticked one keeps it ticked.
    """
    BOX = 18
    GREEN = "#169B46"

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.setCheckable(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = self.fontMetrics()
        return QSize(self.BOX + 8 + fm.horizontalAdvance(self.text()) + 6, max(self.BOX, fm.height()) + 8)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        enabled, checked = self.isEnabled(), self.isChecked()
        green = QColor(self.GREEN if enabled else "#9CB5A5")
        box = QRectF(1.5, (self.height() - self.BOX) / 2 + 0.5, self.BOX - 1, self.BOX - 1)
        if checked:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(green)
        else:
            hover = enabled and self.underMouse()
            p.setPen(QPen(QColor(self.GREEN if hover else "#9CB5A5"), 1.5))
            p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(box, 4, 4)
        if checked:                                   # the check mark
            x, y, w = box.x(), box.y(), box.width()
            tick = QPainterPath()
            tick.moveTo(x + w * 0.22, y + w * 0.53)
            tick.lineTo(x + w * 0.43, y + w * 0.73)
            tick.lineTo(x + w * 0.79, y + w * 0.29)
            pen = QPen(QColor("#FFFFFF"), 2.2)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(tick)
        p.setPen(QColor("#1B2D21" if enabled else "#9AA79F"))
        p.drawText(QRectF(self.BOX + 8, 0, self.width() - self.BOX - 8, self.height()),
                   int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), self.text())
        if self.hasFocus():
            p.setPen(QPen(QColor(self.GREEN), 1, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 4, 4)


class _EmailSetupDialog(QDialog):
    """Enter the Gmail (or other SMTP) address + App password, test the login, and save to config.ini."""

    def __init__(self, cfg: msg.MessagingConfig, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("Email settings")
        self.setMinimumWidth(520)
        info = QLabel("Use your Gmail address and a Google <b>App password</b> (Google Account > Security > "
                      "2-Step Verification > App passwords). Your normal Gmail password will be refused. "
                      "Spaces in the App password are fine.")
        info.setWordWrap(True)
        info.setObjectName("muted")
        shown = "" if msg._is_placeholder(cfg.email.username) else cfg.email.username
        self.user = QLineEdit(shown)
        self.user.setPlaceholderText("yourfarm@gmail.com")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        has_pw = bool(cfg.email.password) and not msg._is_placeholder(cfg.email.password)
        self.password.setPlaceholderText("A password is saved - leave blank to keep it" if has_pw else "Paste the App password")
        self.result = QLabel("")
        self.result.setWordWrap(True)
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow(QLabel("Email address"), self.user)
        form.addRow(QLabel("App password"), self.password)
        test = QPushButton("Test connection")
        test.clicked.connect(self._test)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(test)
        row.addStretch()
        row.addWidget(buttons)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addWidget(info)
        lay.addLayout(form)
        lay.addWidget(self.result)
        lay.addLayout(row)

    def _values(self) -> tuple[str, str]:
        pw = self.password.text().strip() or ("" if msg._is_placeholder(self.cfg.email.password) else self.cfg.email.password)
        return self.user.text().strip(), pw

    def _test(self) -> None:
        user, pw = self._values()
        try:
            probe = msg.EmailConfig(**{**self.cfg.email.__dict__, "username": user, "password": pw, "from_address": user})
        except TypeError:
            return
        self.result.setText("Checking with the mail server...")
        self.result.repaint()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            ok, detail = msg.verify_smtp(probe)
        finally:
            QApplication.restoreOverrideCursor()
        self.result.setStyleSheet("color: #166534;" if ok else "color: #B91C1C;")
        self.result.setText(("✔ " if ok else "✖ ") + detail)

    def _save(self) -> None:
        user, pw = self._values()
        try:
            msg.save_email_config(user, pw)
        except msg.MessagingError as exc:
            QMessageBox.warning(self, "Email settings", str(exc))
            return
        self.accept()


class _WhatsAppSetupDialog(QDialog):
    """Paste the WhatsApp Business Cloud API access token and Phone number ID, test them, and save to config.ini."""

    def __init__(self, cfg: msg.MessagingConfig, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.setWindowTitle("WhatsApp settings")
        self.setMinimumWidth(520)
        info = QLabel("In Meta for Developers open your app > WhatsApp > <b>API Setup</b>. Copy the <b>Phone number ID</b> "
                      "(digits, not your phone number) and an <b>access token</b>. A permanent System User token is "
                      "recommended: the temporary one shown on that page stops working after 24 hours.")
        info.setWordWrap(True)
        info.setObjectName("muted")
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText("A token is saved - leave blank to keep it" if cfg.whatsapp.access_token
                                      else "Paste the access token")
        self.phone_id = QLineEdit(cfg.whatsapp.phone_number_id)
        self.phone_id.setPlaceholderText("Phone number ID, e.g. 109876543210987")
        self.result = QLabel("")
        self.result.setWordWrap(True)
        form = QFormLayout()
        form.setSpacing(10)
        form.addRow(QLabel("Access token"), self.token)
        form.addRow(QLabel("Phone number ID"), self.phone_id)
        test = QPushButton("Test connection")
        test.clicked.connect(self._test)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(test)
        row.addStretch()
        row.addWidget(buttons)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addWidget(info)
        lay.addLayout(form)
        lay.addWidget(self.result)
        lay.addLayout(row)

    def _values(self) -> tuple[str, str]:
        return (self.token.text().strip() or self.cfg.whatsapp.access_token), self.phone_id.text().strip()

    def _test(self) -> None:
        token, pid = self._values()
        self.result.setText("Checking with WhatsApp...")
        self.result.repaint()
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            ok, detail = msg.verify_whatsapp(token, pid, self.cfg.whatsapp.api_version)
        finally:
            QApplication.restoreOverrideCursor()
        self.result.setStyleSheet("color: #166534;" if ok else "color: #B91C1C;")
        self.result.setText(("✔ " if ok else "✖ ") + detail)

    def _save(self) -> None:
        token, pid = self._values()
        try:
            msg.save_whatsapp_config(token, pid)
        except msg.MessagingError as exc:
            QMessageBox.warning(self, "WhatsApp settings", str(exc))
            return
        self.accept()


class NotifyDialog(QDialog):
    """people: list of Worker / Farmer objects. default_text(person | None) gives the suggested message."""

    def __init__(self, store, current_user, people, noun: str, default_text, selected=None, parent=None):
        super().__init__(parent)
        self.store, self.user = store, current_user
        self.people, self.noun, self._default_text = list(people), noun, default_text
        self.cfg = msg.MessagingConfig.load()
        self.queue = mq.MessageQueue(store.db)
        self._skipped: list = []
        self._thread: _SendThread | None = None
        self._dirty = False
        self._setting_text = False
        self.setWindowTitle(f"Notify {noun}")
        self.setMinimumWidth(560)

        form = QFormLayout()
        form.setSpacing(10)

        self.who = QComboBox()
        self.who.addItem(f"All {noun.lower()} ({len(self.people)})", None)
        for p in self.people:
            self.who.addItem(p.full_name, p.id)
        form.addRow(QLabel("Send to"), self.who)

        self.r_email, self.r_wa = _TickOption("Email"), _TickOption("WhatsApp")
        self.channel_group = QButtonGroup(self)
        self.channel_group.setExclusive(True)             # exactly one stays ticked
        self.channel_group.addButton(self.r_email)
        self.channel_group.addButton(self.r_wa)
        self.r_email.setChecked(True)
        chan = QHBoxLayout()
        chan.addWidget(self.r_email)
        chan.addWidget(self.r_wa)
        chan.addStretch()
        self.email_settings = QPushButton("Email settings...")
        self.email_settings.setToolTip("Enter and test your Gmail address and App password")
        self.email_settings.clicked.connect(self._open_email_settings)
        chan.addWidget(self.email_settings)
        self.wa_settings = QPushButton("WhatsApp settings...")
        self.wa_settings.setToolTip("Enter and test your WhatsApp Business access token and Phone number ID")
        self.wa_settings.clicked.connect(self._open_wa_settings)
        chan.addWidget(self.wa_settings)
        form.addRow(QLabel("Send by"), chan)

        self.subject = QLineEdit("Message from GreenGrow Farm")
        self.subject_label = QLabel("Subject")
        form.addRow(self.subject_label, self.subject)

        self.body = QPlainTextEdit()
        self.body.setMinimumHeight(120)
        self.body.setPlaceholderText("Write your message here...")
        form.addRow(QLabel("Message"), self.body)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setObjectName("muted")

        self.results = QTableWidget(0, 4)
        self.results.setHorizontalHeaderLabels(["Recipient", "Sent to", "Result", "Details"])
        self.results.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results.verticalHeader().setVisible(False)
        self.results.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.results.setMinimumHeight(130)
        self.results.hide()

        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self._send)
        self.close_btn = QPushButton("Close")
        self.close_btn.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self.close_btn)
        row.addWidget(self.send_btn)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)
        lay.addLayout(form)
        lay.addWidget(self.status)
        lay.addWidget(self.results)
        lay.addLayout(row)

        if selected is not None:
            idx = self.who.findData(selected.id)
            if idx >= 0:
                self.who.setCurrentIndex(idx)
        self._set_default_text()
        self.body.textChanged.connect(self._on_text_edited)
        self.who.currentIndexChanged.connect(self._on_target_changed)
        self.channel_group.buttonToggled.connect(lambda *_: self._on_channel_changed())
        self._on_channel_changed()

    # ---- helpers
    def _selected_people(self):
        pid = self.who.currentData()
        return self.people if pid is None else [p for p in self.people if p.id == pid]

    def _selected_person(self):
        pid = self.who.currentData()
        return next((p for p in self.people if p.id == pid), None)

    def _channel(self) -> str:
        return msg.EMAIL if self.r_email.isChecked() else msg.WHATSAPP

    def _recipients(self):
        return [msg.Recipient(p.full_name, p.email or "", p.phone or "") for p in self._selected_people()]

    def _set_default_text(self) -> None:
        self._setting_text = True
        self.body.setPlainText(self._default_text(self._selected_person()))
        self._setting_text = False
        self._dirty = False

    def _on_text_edited(self) -> None:
        if not self._setting_text:
            self._dirty = True

    def _on_target_changed(self) -> None:
        if not self._dirty:                      # never overwrite text the user has typed
            self._set_default_text()
        self._update_status()

    def _on_channel_changed(self) -> None:
        email = self._channel() == msg.EMAIL
        self.subject.setVisible(email)
        self.subject_label.setVisible(email)
        self.wa_settings.setVisible(not email)
        self.email_settings.setVisible(email)
        self._update_status()

    def _open_email_settings(self) -> None:
        if _EmailSetupDialog(self.cfg, self).exec() == QDialog.DialogCode.Accepted:
            self.cfg = msg.MessagingConfig.load()
            self._update_status()

    def _open_wa_settings(self) -> None:
        if _WhatsAppSetupDialog(self.cfg, self).exec() == QDialog.DialogCode.Accepted:
            self.cfg = msg.MessagingConfig.load()      # pick up the values just saved
            self._update_status()

    def _update_status(self) -> None:
        channel = self._channel()
        people = self._recipients()
        bad = [(r.name, msg.check_recipient(r, channel, self.cfg)) for r in people]
        bad = [(n, why) for n, why in bad if why]
        ok = len(people) - len(bad)
        text = f"{ok} of {len(people)} can be reached by {channel}."
        if bad:
            shown = "; ".join(f"{n} ({why})" for n, why in bad[:4])
            text += f" Will be skipped: {shown}" + (f" and {len(bad) - 4} more" if len(bad) > 4 else "") + "."
        if self.cfg.problems(channel):
            text += f"\n{self.cfg.setup_hint(channel)}"
        try:
            waiting = self.queue.pending_count()
        except Exception:
            waiting = 0
        if waiting:
            text += f"\n{waiting} earlier message(s) are saved in the queue and will be sent automatically."
        self.status.setText(text)
        self.send_btn.setEnabled(self._thread is None and bool(people))

    # ---- sending
    def _send(self) -> None:
        channel, recipients = self._channel(), self._recipients()
        if not self.body.toPlainText().strip():
            QMessageBox.warning(self, "Notify", "Please write a message first.")
            return
        if self.cfg.problems(channel):
            QMessageBox.warning(self, f"{channel} not set up", self.cfg.setup_hint(channel))
            return
        reachable = [r for r in recipients if not msg.check_recipient(r, channel, self.cfg)]
        if not reachable:
            QMessageBox.warning(self, "Notify", f"None of the selected people has a valid {channel} contact.")
            return
        who = recipients[0].name if len(recipients) == 1 else f"{len(reachable)} people"
        ask = QMessageBox.question(self, "Send message", f"Send this {channel} message to {who} now?")
        if ask != QMessageBox.StandardButton.Yes:
            return
        try:                      # 1. save every message in PostgreSQL first, so nothing can be lost
            ids, self._skipped = self.queue.enqueue(
                recipients, channel, self.subject.text(), self.body.toPlainText(), self.cfg,
                created_by=getattr(self.user, "username", "") or "", audience=self.noun,
                person_ids={p.full_name: p.id for p in self.people})
        except msg.MessagingError as exc:
            QMessageBox.warning(self, "Notify", str(exc))
            return
        except Exception as exc:
            QMessageBox.critical(self, "Message not saved", f"Could not save the message in the database queue: {exc}")
            return
        self.results.setRowCount(0)
        self.results.show()
        for o in self._skipped:
            self._add_row(o)
        self._lock_inputs(True)
        self.send_btn.setText("Sending...")
        # 2. deliver them in the background (undelivered ones stay queued and are retried automatically)
        self._thread = _SendThread(self.store.db, ids, self.cfg, self)
        self._thread.progress.connect(self._on_progress)
        self._thread.finished_ok.connect(self._on_done)
        self._thread.failed.connect(self._on_failed)
        self._thread.start()

    def _lock_inputs(self, busy: bool) -> None:
        for w in (self.r_email, self.r_wa, self.who, self.send_btn):
            w.setEnabled(not busy)

    def _add_row(self, o) -> None:
        row = self.results.rowCount()
        self.results.insertRow(row)
        label, colour = {"Sent": ("✔ Sent", QColor("#166534")),
                         "Queued": ("⏳ Queued", QColor("#B46308"))}.get(o.state, ("✖ Failed", QColor("#B91C1C")))
        status = QTableWidgetItem(label)
        status.setForeground(colour)
        for c, item in enumerate((QTableWidgetItem(o.recipient), QTableWidgetItem(o.target or "—"), status,
                                  QTableWidgetItem(o.detail))):
            item.setToolTip(o.detail)
            self.results.setItem(row, c, item)

    def _on_progress(self, done: int, total: int, o) -> None:
        self._add_row(o)
        self.send_btn.setText(f"Sending... {done}/{total}")

    def _finish_ui(self) -> None:
        self.send_btn.setText("Send")
        self._thread = None
        self._lock_inputs(False)
        self._update_status()

    def _on_failed(self, reason: str) -> None:
        self._finish_ui()
        QMessageBox.warning(self, "Message saved", reason)

    def _on_done(self, outcomes: list) -> None:
        self._finish_ui()
        results = list(self._skipped) + list(outcomes)
        sent = sum(1 for r in results if r.state == "Sent")
        queued = sum(1 for r in results if r.state == "Queued")
        failed = sum(1 for r in results if r.state == "Failed")
        channel = results[0].channel if results else self._channel()
        audit = getattr(self.store, "audit", None)
        if audit is not None:
            audit.record(self.user, "Message sent", self.noun, None, channel,
                         f"{sent} delivered, {queued} queued for retry, {failed} failed (via {channel})")
        if failed == 0 and queued == 0:
            QMessageBox.information(self, "Message sent", f"Delivered to {sent} of {len(results)} recipient(s) by {channel}.")
        elif queued and sent + failed == 0:
            QMessageBox.information(self, "Message queued",
                                    f"{queued} message(s) could not be delivered yet and are saved in the queue. "
                                    "GreenGrow will keep retrying automatically while it is open. See the list for the reason.")
        elif sent == 0 and queued == 0:
            QMessageBox.critical(self, "Message not sent", f"No message was delivered ({failed} failed). See the list for the reason.")
        else:
            QMessageBox.warning(self, "Partly sent", f"Delivered to {sent}, queued for automatic retry {queued}, "
                                                     f"failed for {failed}. See the list for the reasons.")

    def reject(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            QMessageBox.information(self, "Notify", "Please wait - the messages are still being sent.")
            return
        super().reject()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._thread is not None and self._thread.isRunning():
            event.ignore()
            return
        super().closeEvent(event)
