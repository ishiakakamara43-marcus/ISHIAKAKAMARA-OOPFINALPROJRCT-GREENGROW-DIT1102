"""Generic add/edit form built automatically from an entity's FIELDS, plus User & Profile dialogs."""
from __future__ import annotations

from datetime import date, datetime

from PyQt6.QtCore import QDate, QDateTime, Qt
from PyQt6.QtGui import QImageReader, QPixmap
from PyQt6.QtWidgets import (
    QFileDialog,
    QApplication,
    QFrame,
    QPushButton,
    QScrollArea,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDateTimeEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..models import User
from ..services import images as user_images
from .icons import IMAGE_BUS, card_default_files, card_photo, load_photo, make_avatar, make_person_photo, resolve_photo


# One height standard for every Add/Edit dialog. 540 px matches the natural height of the approved
# Greenhouse / Field dialog (5 fields + picture picker); taller forms scroll inside the dialog.
STANDARD_DIALOG_MAX_HEIGHT = 540


def dialog_height_cap(widget=None) -> int:
    """Standard max dialog height, never more than ~90% of the available screen."""
    screen = None
    try:
        screen = (widget.screen() if widget is not None else None) or QApplication.primaryScreen()
    except Exception:
        screen = QApplication.primaryScreen()
    if screen is None:
        return STANDARD_DIALOG_MAX_HEIGHT
    return max(320, min(STANDARD_DIALOG_MAX_HEIGHT, int(screen.availableGeometry().height() * 0.9)))


def add_scrolling_form(dialog, root, content_layout, footer_widgets=()) -> None:
    """Put `content_layout` in a vertical scroll area; `footer_widgets` (hint, Save/Cancel) stay fixed below.

    The dialog never grows past the standard height: short forms keep their natural size,
    long forms scroll inside the dialog and Save/Cancel remain visible.
    """
    body = QWidget()
    body.setObjectName("dialogFormBody")
    body.setStyleSheet("QWidget#dialogFormBody { background: transparent; }")
    body.setLayout(content_layout)
    content_layout.setContentsMargins(0, 0, 6, 0)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
    scroll.viewport().setAutoFillBackground(False)
    scroll.setWidget(body)
    root.addWidget(scroll, 1)
    footer_h = 0
    for w in footer_widgets:
        root.addWidget(w)
        footer_h += w.sizeHint().height() + root.spacing()
    margins = root.contentsMargins()
    chrome = margins.top() + margins.bottom() + footer_h
    cap = dialog_height_cap(dialog)
    natural = body.sizeHint().height()
    scroll.setMinimumHeight(max(120, min(natural, cap - chrome)))
    dialog.setMaximumHeight(cap)
    dialog._gg_scroll = scroll
    from .smooth import install_smooth_scrolling
    install_smooth_scrolling(scroll)


class _OptionalDateWidget(QWidget):
    """Date picker with a checkbox so optional dates (like Expiry date) can be left blank."""

    def __init__(self, value: date | None = None, parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.chk = QCheckBox("Set date")
        self.chk.setChecked(value is not None)
        self.edit = QDateEdit(QDate.currentDate())
        self.edit.setCalendarPopup(True)
        self.edit.setDisplayFormat("yyyy-MM-dd")
        if isinstance(value, date):
            self.edit.setDate(QDate(value.year, value.month, value.day))
        self.edit.setEnabled(self.chk.isChecked())
        self.chk.toggled.connect(self.edit.setEnabled)
        lay.addWidget(self.chk)
        lay.addWidget(self.edit, 1)

    def value(self) -> date | None:
        return self.edit.date().toPyDate() if self.chk.isChecked() else None


class _ImagePicker(QWidget):
    """Preview + 'Choose image...' + 'Use default image' for crop / greenhouse / field records.

    Nothing is written to disk until the record is saved (pressing Cancel keeps the old picture).
    """

    PREVIEW_W, PREVIEW_H = 220, 124

    def __init__(self, kind: str, key: str, slot: str | None, parent=None):
        super().__init__(parent)
        self.kind, self.key, self.slot = kind, key, slot
        self.pending_path: str | None = None   # new picture chosen but not saved yet
        self.reset_requested = False           # user asked for the built-in picture

        self.preview = QLabel()
        self.preview.setFixedSize(self.PREVIEW_W, self.PREVIEW_H)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet("background: #EEF5F0; border: 1px solid #D5E5DA; border-radius: 8px;")
        self.note = QLabel("")
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        choose = QPushButton("Choose image...")
        choose.setToolTip("Pick a picture from your computer to replace the current one")
        choose.clicked.connect(self._choose)
        self.default_btn = QPushButton("Use default image")
        self.default_btn.setToolTip("Go back to the picture that came with GreenGrow")
        self.default_btn.clicked.connect(self._use_default)

        btns = QHBoxLayout()
        btns.setSpacing(6)
        btns.addWidget(choose)
        btns.addWidget(self.default_btn)
        btns.addStretch()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(self.preview)
        lay.addLayout(btns)
        lay.addWidget(self.note)
        self._show_current()

    # -- preview (drawn at the screen's real pixel density so it stays sharp)
    def _show_pixmap(self, pm: QPixmap | None) -> None:
        if pm is None or pm.isNull():
            self.preview.setPixmap(QPixmap())
            self.preview.setText("No picture")
            return
        dpr = max(1.0, self.devicePixelRatioF())
        scaled = pm.scaled(
            int(self.PREVIEW_W * dpr), int(self.PREVIEW_H * dpr),
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(dpr)
        self.preview.setPixmap(scaled)

    def _show_current(self) -> None:
        has_user_pic = user_images.has_override(self.slot)
        self._show_pixmap(card_photo(self.kind, self.key, self.slot))
        self.default_btn.setEnabled(has_user_pic)
        if has_user_pic:
            self.note.setText("Using your own picture.")
        elif self.preview.pixmap() is None or self.preview.pixmap().isNull():
            self.note.setText("No picture yet - choose one, or GreenGrow's drawn artwork is used.")
        else:
            self.note.setText("Using the built-in picture.")

    def _choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a new image", "", user_images.FILE_DIALOG_FILTER)
        if not path:
            return
        try:
            user_images.validate_source(path)
        except user_images.ImageError as exc:
            QMessageBox.warning(self, "Change image", str(exc))
            return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        img = reader.read()
        if img.isNull():
            QMessageBox.warning(self, "Change image", "That picture could not be opened. Please choose a PNG or JPG image.")
            return
        self.pending_path, self.reset_requested = path, False
        self._show_pixmap(QPixmap.fromImage(img))
        self.default_btn.setEnabled(True)
        self.note.setText("New picture selected - press Save to keep it.")

    def _use_default(self) -> None:
        self.pending_path, self.reset_requested = None, True
        pm = None
        for name in card_default_files(self.kind, self.key):
            if name:
                pm = load_photo(name)
                if pm is not None:
                    break
        self._show_pixmap(pm)
        self.default_btn.setEnabled(False)
        self.note.setText("Built-in picture will be used after you press Save.")

    def apply(self, slot: str | None) -> None:
        """Write the choice to disk for the saved record (called after the record was stored)."""
        if not slot:
            return
        if self.pending_path:
            user_images.set_override(slot, self.pending_path)
            IMAGE_BUS.changed.emit(slot)
        elif self.reset_requested:
            if user_images.clear_override(slot):
                IMAGE_BUS.changed.emit(slot)


class _ProfilePicker(QWidget):
    """Round profile-picture upload for a Worker or Farmer: preview, upload, replace and remove.

    Nothing is written to disk until the record is saved (pressing Cancel keeps the old picture).
    """

    PREVIEW = 96

    def __init__(self, name_getter, slot: str | None, parent=None):
        super().__init__(parent)
        self._name = name_getter               # callable returning the name typed in the form so far
        self.slot = slot
        self.pending_path: str | None = None   # new picture chosen but not saved yet
        self.remove_requested = False          # user asked to remove the saved picture
        self._pending_pm: QPixmap | None = None

        self.preview = QLabel()
        self.preview.setFixedSize(self.PREVIEW, self.PREVIEW)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet("background: transparent;")
        self.note = QLabel("")
        self.note.setObjectName("muted")
        self.note.setWordWrap(True)
        self.upload_btn = QPushButton("Upload picture...")
        self.upload_btn.setToolTip("Pick a profile picture from your computer")
        self.upload_btn.clicked.connect(self._choose)
        self.remove_btn = QPushButton("Remove picture")
        self.remove_btn.setToolTip("Go back to the initials avatar")
        self.remove_btn.clicked.connect(self._remove)

        btns = QVBoxLayout()
        btns.setSpacing(6)
        btns.addWidget(self.upload_btn)
        btns.addWidget(self.remove_btn)
        btns.addWidget(self.note)
        btns.addStretch()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        lay.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(btns, 1)
        self._show_current()

    def _has_saved_picture(self) -> bool:
        return user_images.has_override(self.slot)

    def _render(self) -> None:
        if self.pending_path and self._pending_pm is not None:
            pm = make_person_photo(self._pending_pm, self.PREVIEW)
        elif self._has_saved_picture() and not self.remove_requested:
            photo = resolve_photo(self.slot)
            pm = make_person_photo(photo, self.PREVIEW) if photo is not None else make_avatar(self._name() or "GG", self.PREVIEW)
        else:
            pm = make_avatar(self._name() or "GG", self.PREVIEW)
        self.preview.setPixmap(pm)

    def _show_current(self) -> None:
        self._render()
        has_pic = (self._has_saved_picture() and not self.remove_requested) or bool(self.pending_path)
        self.upload_btn.setText("Replace picture..." if has_pic else "Upload picture...")
        self.remove_btn.setEnabled(has_pic)
        if self.pending_path:
            self.note.setText("New picture selected - press Save to keep it.")
        elif self.remove_requested:
            self.note.setText("The picture will be removed when you press Save.")
        elif self._has_saved_picture():
            self.note.setText("Showing the saved profile picture.")
        else:
            self.note.setText("No profile picture yet. PNG, JPG, WEBP or BMP.")

    def refresh_initials(self) -> None:
        """Re-draw the initials avatar when the name field changes (only matters while there is no picture)."""
        if not self.pending_path and not (self._has_saved_picture() and not self.remove_requested):
            self._render()

    def _choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a profile picture", "", user_images.FILE_DIALOG_FILTER)
        if not path:
            return
        try:
            user_images.validate_source(path)
        except user_images.ImageError as exc:
            QMessageBox.warning(self, "Profile picture", str(exc))
            return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        img = reader.read()
        if img.isNull():
            QMessageBox.warning(self, "Profile picture", "That picture could not be opened. Please choose a PNG or JPG image.")
            return
        self.pending_path, self.remove_requested = path, False
        self._pending_pm = QPixmap.fromImage(img)
        self._show_current()

    def _remove(self) -> None:
        self.pending_path, self._pending_pm = None, None
        self.remove_requested = self._has_saved_picture()
        self._show_current()

    def apply(self, slot: str | None) -> None:
        """Write the choice to disk for the saved record (called after the record was stored)."""
        if not slot:
            return
        if self.pending_path:
            user_images.set_override(slot, self.pending_path)   # replaces (and deletes) any earlier picture
            IMAGE_BUS.changed.emit(slot)
        elif self.remove_requested:
            if user_images.clear_override(slot):
                IMAGE_BUS.changed.emit(slot)


class EntityDialog(QDialog):
    def __init__(self, store, entity_cls, entity=None, parent=None, fixed=None, defaults=None):
        super().__init__(parent)
        self.store, self.cls, self.source = store, entity_cls, entity
        self.fixed = dict(fixed or {})          # fields that are preset and not shown (e.g. the person of an activity)
        self.defaults = dict(defaults or {})    # starting values for a new record
        self.entity = None
        singular = entity_cls.TITLE[:-1] if entity_cls.TITLE.endswith("s") else entity_cls.TITLE
        self.setWindowTitle(("Edit " if entity else "Add ") + singular)
        self.setMinimumWidth(480)   # +scrollbar room
        self._widgets = {}
        form = QFormLayout()
        form.setSpacing(10)
        for spec in entity_cls.visible_fields():
            if spec.name in self.fixed:
                continue
            start = getattr(entity, spec.name, spec.default) if entity else self.defaults.get(spec.name, spec.default)
            w = self._make_widget(spec, start)
            w.setToolTip(spec.label + ("" if spec.required else " (optional)"))
            w.setAccessibleName(spec.label)
            label = QLabel(spec.label + (" *" if spec.required else ""))
            label.setBuddy(w)
            form.addRow(label, w)
            self._widgets[spec.name] = w
        self.image_picker = None
        if user_images.supports_images(entity_cls):
            kind = user_images.card_kind(entity_cls)
            key = user_images.card_key(entity) if entity else ""
            slot = user_images.entity_slot(entity) if entity else None
            self.image_picker = _ImagePicker(kind, key, slot)
            form.addRow(QLabel("Image"), self.image_picker)
        self.profile_picker = None
        if user_images.supports_profile_picture(entity_cls):
            slot = user_images.entity_slot(entity) if entity else None
            self.profile_picker = _ProfilePicker(
                lambda: self._widgets["full_name"].text() if "full_name" in self._widgets else "", slot)
            form.addRow(QLabel("Profile picture"), self.profile_picker)
            name_edit = self._widgets.get("full_name")
            if isinstance(name_edit, QLineEdit):
                name_edit.textChanged.connect(lambda *_: self.profile_picker.refresh_initials())
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        hint = QLabel("* required")
        hint.setObjectName("muted")
        add_scrolling_form(self, layout, form, (hint, buttons))

    def _make_widget(self, spec, value):
        k = spec.kind
        if k == "bool":
            w = QCheckBox()
            w.setChecked(bool(value))
        elif k == "choice":
            w = QComboBox()
            w.addItems(spec.choices)
            if value in spec.choices:
                w.setCurrentText(value)
        elif k == "ref":
            w = QComboBox()
            if not spec.required:
                w.addItem("- none -", None)
            for item in self.store.table(spec.ref).all():
                w.addItem(item.summary(), item.id)
            idx = w.findData(value)
            if idx >= 0:
                w.setCurrentIndex(idx)
        elif k == "float":
            w = QDoubleSpinBox()
            w.setRange(spec.minimum if spec.minimum is not None else -1e9, 1e9)
            w.setDecimals(2)
            w.setValue(float(value or 0))
        elif k == "int":
            w = QSpinBox()
            w.setRange(int(spec.minimum or 0), 10**9)
            w.setValue(int(value or 0))
        elif k == "date":
            if not spec.required:
                return _OptionalDateWidget(value if isinstance(value, date) else None)
            w = QDateEdit(QDate.currentDate())
            w.setCalendarPopup(True)
            w.setDisplayFormat("yyyy-MM-dd")
            if isinstance(value, date):
                w.setDate(QDate(value.year, value.month, value.day))
        elif k == "datetime":
            w = QDateTimeEdit(QDateTime.currentDateTime())
            w.setCalendarPopup(True)
            w.setDisplayFormat("yyyy-MM-dd HH:mm")
            if isinstance(value, datetime):
                w.setDateTime(QDateTime(value.year, value.month, value.day, value.hour, value.minute))
        else:
            w = QLineEdit("" if value is None else str(value))
        return w

    def _read(self, spec):
        w = self._widgets[spec.name]
        if isinstance(w, _OptionalDateWidget):
            return w.value()
        if isinstance(w, QCheckBox):
            return w.isChecked()
        if isinstance(w, QComboBox):
            return w.currentData() if spec.kind == "ref" else w.currentText()
        if isinstance(w, (QDoubleSpinBox, QSpinBox)):
            return w.value()
        if isinstance(w, QDateTimeEdit):
            return w.dateTime().toPyDateTime()
        if isinstance(w, QDateEdit):
            return w.date().toPyDate()
        return w.text()

    def accept(self):
        try:
            values = {}
            for s in self.cls.FIELDS:
                if s.name in self.fixed:
                    values[s.name] = self.fixed[s.name]
                elif s.hidden:
                    values[s.name] = getattr(self.source, s.name, s.default) if self.source else s.default
                else:
                    values[s.name] = self._read(s)
            entity = self.cls(id=self.source.id if self.source else None, **values)
            entity.validate()
        except ValueError as exc:
            QMessageBox.warning(self, "Please check the form", str(exc))
            return
        self.entity = entity
        super().accept()


def save_entity(parent, store, cls, entity=None, fixed=None, defaults=None) -> bool:
    """Open the dialog, then persist. Returns True when something was saved.

    `fixed` presets fields that are not shown (e.g. which worker an activity belongs to);
    `defaults` gives starting values for a new record.
    """
    dlg = EntityDialog(store, cls, entity, parent, fixed=fixed, defaults=defaults)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    try:
        repo = store.repo(cls)
        old_slot = user_images.entity_slot(entity) if entity else None
        repo.update(dlg.entity) if entity else repo.add(dlg.entity)
    except Exception as exc:  # database errors
        QMessageBox.critical(parent, "Database error", str(exc))
        return False
    if dlg.image_picker is not None:
        new_slot = user_images.entity_slot(dlg.entity)
        try:
            user_images.rename_slot(old_slot, new_slot)   # keep the picture if the code was renamed
            if entity is None and not dlg.image_picker.pending_path:
                user_images.clear_override(new_slot)      # a brand-new record never inherits an old picture
            dlg.image_picker.apply(new_slot)
        except (user_images.ImageError, OSError) as exc:
            QMessageBox.warning(parent, "Change image", f"The record was saved, but the picture could not be stored:\n{exc}")
    if getattr(dlg, "profile_picker", None) is not None:
        try:
            new_slot = user_images.entity_slot(dlg.entity)
            if entity is None and not dlg.profile_picker.pending_path:
                user_images.clear_override(new_slot)   # a brand-new record never inherits an old picture
            dlg.profile_picker.apply(new_slot)
        except (user_images.ImageError, OSError) as exc:
            QMessageBox.warning(parent, "Profile picture", f"The record was saved, but the picture could not be stored:\n{exc}")
    return True


class UserFormDialog(QDialog):
    """Admin dialog to create or edit a system User with hashed password and role."""

    def __init__(self, auth_service, user: User | None = None, parent=None):
        super().__init__(parent)
        self.auth = auth_service
        self.source = user
        self.setWindowTitle("Edit User Account" if user else "Create New User")
        self.setMinimumWidth(440)

        form = QFormLayout()
        form.setSpacing(10)
        self.username = QLineEdit(user.username if user else "")
        self.username.setEnabled(user is None)
        self.full_name = QLineEdit(user.full_name if user else "")
        self.email = QLineEdit((user.email or "") if user else "")
        self.phone = QLineEdit((user.phone or "") if user else "")
        self.location = QLineEdit((user.location or "Kambia, Sierra Leone") if user else "Kambia, Sierra Leone")
        self.role_box = QComboBox()
        self.role_box.addItems(User.ROLES)
        if user:
            self.role_box.setCurrentText(user.user_role)
        self.active_chk = QCheckBox("Account is active")
        self.active_chk.setChecked(user.is_active if user else True)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Leave blank to keep current" if user else "Minimum 4 characters")

        form.addRow("Username *", self.username)
        form.addRow("Full name *", self.full_name)
        form.addRow("Role *", self.role_box)
        form.addRow("Email", self.email)
        form.addRow("Phone", self.phone)
        form.addRow("Location", self.location)
        form.addRow("Password" + ("" if user else " *"), self.password)
        form.addRow("Status", self.active_chk)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        add_scrolling_form(self, lay, form, (buttons,))

    def _save(self):
        try:
            if self.source is None:
                self.auth.create_user(
                    username=self.username.text().strip(),
                    full_name=self.full_name.text().strip(),
                    password=self.password.text(),
                    user_role=self.role_box.currentText(),
                    email=self.email.text().strip() or None,
                    phone=self.phone.text().strip() or None,
                    location=self.location.text().strip() or None,
                    is_active=self.active_chk.isChecked(),
                )
            else:
                self.source.full_name = self.full_name.text().strip()
                self.source.email = self.email.text().strip() or None
                self.source.phone = self.phone.text().strip() or None
                self.source.location = self.location.text().strip() or None
                self.source.user_role = self.role_box.currentText()
                self.source.is_active = self.active_chk.isChecked()
                pw_changed = bool(self.password.text())
                if pw_changed:
                    self.source.set_password(self.password.text())
                self.auth.store.repo(User).update(self.source)
                if pw_changed:
                    self.auth.store.audit.record(getattr(self.auth.store, "actor", None), "Password changed",
                                                 "Users", self.source.id, self.source.username, "Password reset")
        except Exception as exc:
            QMessageBox.warning(self, "Could not save user", str(exc))
            return
        self.accept()


class ProfileDialog(QDialog):
    """Edit the currently logged-in user's personal profile details."""

    def __init__(self, auth_service, user: User, parent=None):
        super().__init__(parent)
        self.auth = auth_service
        self.user = user
        self.setWindowTitle("Edit Profile")
        self.setMinimumWidth(420)

        form = QFormLayout()
        form.setSpacing(10)
        self.full_name = QLineEdit(user.full_name or "")
        self.email = QLineEdit(user.email or "")
        self.phone = QLineEdit(user.phone or "")
        self.location = QLineEdit(user.location or "")
        form.addRow("Full name *", self.full_name)
        form.addRow("Email", self.email)
        form.addRow("Phone", self.phone)
        form.addRow("Location", self.location)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.addLayout(form)
        lay.addWidget(buttons)

    def _save(self):
        try:
            self.auth.update_profile(
                self.user,
                self.full_name.text().strip(),
                self.email.text().strip() or None,
                self.phone.text().strip() or None,
                self.location.text().strip() or None,
            )
        except Exception as exc:
            QMessageBox.warning(self, "Could not update profile", str(exc))
            return
        self.accept()
