"""Settings page matching GreenGrow Reference Image 2 (Account, Security, Farm, Preferences, Data, Users, Notifications, Danger Zone)."""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..services import images as user_images
from ..services.i18n import LANGUAGES, normalize_language, tr
from ..models import EXPORTABLE_ENTITIES, Entity, User
from .detail_view import ImageViewerDialog, make_clickable
from .audit_dialog import ActivityLogDialog
from .dialogs import ProfileDialog, UserFormDialog
from .icons import (
    BANNER_IMAGES,
    IMAGE_BUS,
    LOGIN_PHOTO,
    PROMO_IMAGE,
    PageHeader,
    avatar_for_user,
    choose_and_set_image,
    find_avatar_file,
    make_avatar,
    make_pixmap,
    reset_image,
    resolve_photo,
    save_avatar,
)
from .widgets import Panel, StatusBadge, ToggleSwitch


def _fill(box: QComboBox, values) -> None:
    """Show translated text but keep the English value as data, so saved settings never change language."""
    for v in values:
        box.addItem(tr(v), v)


def _value(box: QComboBox) -> str:
    return box.currentData() or box.currentText()


class SettingsPage(QScrollArea):
    settings_changed = pyqtSignal()
    logout_requested = pyqtSignal()
    language_changed = pyqtSignal()

    def __init__(self, store, auth_service, settings_service, current_user: User, parent=None):
        super().__init__(parent)
        self.store = store
        self.auth = auth_service
        self.settings = settings_service
        self.current_user = current_user

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        body = QWidget()
        body.setObjectName("page")
        self.setWidget(body)

        root = QVBoxLayout(body)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(12)

        root.addWidget(
            PageHeader(
                "Settings",
                "Manage your system preferences, account security, and user roles",
                "Customize. Control.\nOptimize!",
                "settings",
            )
        )

        # ---- 3-Column Card Layout matching Reference Image 2 ----
        cols = QHBoxLayout()
        cols.setSpacing(12)

        # ==================== COLUMN 1 ====================
        col1 = QVBoxLayout()
        col1.setSpacing(12)

        # Account Information
        acc_panel = Panel("Account Information", "worker")
        edit_prof_btn = QPushButton("Edit Profile")
        edit_prof_btn.setObjectName("primary")
        edit_prof_btn.clicked.connect(self._edit_profile)
        acc_panel.header_layout.addWidget(edit_prof_btn)

        acc_row = QHBoxLayout()
        acc_row.setSpacing(12)
        self.avatar_lbl = QLabel()
        self.avatar_lbl.setFixedSize(72, 72)
        self.avatar_lbl.setStyleSheet("background: transparent;")
        make_clickable(self.avatar_lbl, self._view_avatar)
        acc_info = QVBoxLayout()
        acc_info.setSpacing(4)
        self.name_lbl = QLabel()
        self.name_lbl.setStyleSheet("font-size: 13pt; font-weight: 800; color: #142B1D; background: transparent;")
        self.role_badge = StatusBadge(current_user.user_role)
        self.email_lbl = QLabel()
        self.phone_lbl = QLabel()
        self.loc_lbl = QLabel()
        for l in (self.email_lbl, self.phone_lbl, self.loc_lbl):
            l.setStyleSheet("color: #465B4D; font-size: 8.5pt; background: transparent;")
        acc_info.addWidget(self.name_lbl)
        acc_info.addWidget(self.role_badge, 0, Qt.AlignmentFlag.AlignLeft)
        acc_info.addWidget(self.email_lbl)
        acc_info.addWidget(self.phone_lbl)
        acc_info.addWidget(self.loc_lbl)
        photo_col = QVBoxLayout()
        photo_col.setSpacing(4)
        photo_col.addWidget(self.avatar_lbl, 0, Qt.AlignmentFlag.AlignHCenter)
        photo_btn = QPushButton("Change Photo")
        photo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        photo_btn.setStyleSheet("font-size: 8pt; padding: 3px 8px;")
        photo_btn.clicked.connect(self._change_photo)
        photo_col.addWidget(photo_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        photo_col.addStretch()
        acc_row.addLayout(photo_col)
        acc_row.addLayout(acc_info, 1)
        acc_panel.body.addLayout(acc_row)
        col1.addWidget(acc_panel)

        # Security Settings
        sec_panel = Panel("Security Settings", "lock")
        sec_form = QFormLayout()
        sec_form.setSpacing(8)
        self.cur_pw = QLineEdit()
        self.cur_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.cur_pw.setPlaceholderText("Current password")
        self.new_pw = QLineEdit()
        self.new_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.new_pw.setPlaceholderText("New password (min 4 chars)")
        self.conf_pw = QLineEdit()
        self.conf_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.conf_pw.setPlaceholderText("Confirm new password")
        sec_form.addRow("Current Password", self.cur_pw)
        sec_form.addRow("New Password", self.new_pw)
        sec_form.addRow("Confirm Password", self.conf_pw)
        sec_panel.body.addLayout(sec_form)

        pw_btn = QPushButton("Change Password")
        pw_btn.setObjectName("primary")
        pw_btn.clicked.connect(self._change_password)
        sec_panel.body.addWidget(pw_btn, 0, Qt.AlignmentFlag.AlignRight)
        col1.addWidget(sec_panel)

        # Farm Settings
        farm_panel = Panel("Farm Settings", "greenhouse")
        farm_form = QFormLayout()
        farm_form.setSpacing(8)
        self.farm_name = QLineEdit()
        self.farm_loc = QLineEdit()
        self.farm_size = QLineEdit()
        self.farm_email = QLineEdit()
        farm_form.addRow("Farm Name", self.farm_name)
        farm_form.addRow("Farm Location", self.farm_loc)
        farm_form.addRow("Farm Size (Hectares)", self.farm_size)
        farm_form.addRow("Contact Email", self.farm_email)
        farm_panel.body.addLayout(farm_form)

        can_cfg = self.current_user.can("manage_settings")
        for w in (self.farm_name, self.farm_loc, self.farm_size, self.farm_email):
            w.setEnabled(can_cfg)
        save_farm_btn = QPushButton("Save Settings")
        save_farm_btn.setObjectName("primary")
        save_farm_btn.setEnabled(can_cfg)
        save_farm_btn.clicked.connect(self._save_farm_settings)
        farm_panel.body.addWidget(save_farm_btn, 0, Qt.AlignmentFlag.AlignRight)
        col1.addWidget(farm_panel)
        if self.current_user.can("edit"):
            col1.addWidget(self._build_pictures_panel())
        col1.addStretch()

        # ==================== COLUMN 2 ====================
        col2 = QVBoxLayout()
        col2.setSpacing(12)

        # System Preferences
        pref_panel = Panel("System Preferences", "settings")
        pform = QFormLayout()
        pform.setSpacing(8)
        self.lang_box = QComboBox()
        _fill(self.lang_box, LANGUAGES)
        self.tz_box = QComboBox()
        _fill(self.tz_box, ["GMT +0:00", "WAT +1:00", "UTC", "EST -5:00"])
        self.dfmt_box = QComboBox()
        _fill(self.dfmt_box, ["YYYY-MM-DD", "DD/MM/YYYY", "MM/DD/YYYY"])
        self.tfmt_box = QComboBox()
        _fill(self.tfmt_box, ["12 Hour", "24 Hour"])
        self.curr_box = QComboBox()
        _fill(self.curr_box, ["USD ($)", "SLE (Le)", "EUR (€)", "GBP (£)"])
        self.theme_box = QComboBox()
        _fill(self.theme_box, ["Light Mode", "Soft Mint"])
        for lbl, box in (
            ("Language", self.lang_box),
            ("Timezone", self.tz_box),
            ("Date Format", self.dfmt_box),
            ("Time Format", self.tfmt_box),
            ("Currency", self.curr_box),
            ("Theme", self.theme_box),
        ):
            box.setEnabled(can_cfg)
            pform.addRow(lbl, box)
        pref_panel.body.addLayout(pform)

        save_pref_btn = QPushButton("Save Preferences")
        save_pref_btn.setObjectName("primary")
        save_pref_btn.setEnabled(can_cfg)
        save_pref_btn.clicked.connect(self._save_preferences)
        pref_panel.body.addWidget(save_pref_btn, 0, Qt.AlignmentFlag.AlignRight)
        col2.addWidget(pref_panel)

        # Data Management
        data_panel = Panel("Data Management", "inventory")
        for title, desc, btn_txt, primary, cb in (
            ("Backup Your Data", "Download a ZIP archive of all farm tables.", "Backup Now", True, self._backup_zip),
            ("Reload Data", "Refresh cached records from the database.", "Reload Now", False, self._reload_data),
        ):
            r = QHBoxLayout()
            r.setSpacing(8)
            txt = QLabel(f"<b>{title}</b><br><span style='color:#647569;font-size:8pt;'>{desc}</span>")
            txt.setWordWrap(True)
            txt.setStyleSheet("background: transparent;")
            btn = QPushButton(btn_txt)
            btn.setFixedWidth(118)
            if primary:
                btn.setObjectName("primary")
                btn.setEnabled(self.current_user.can("manage_settings"))   # backup of all data: Admin only
            btn.clicked.connect(cb)
            r.addWidget(txt, 1)
            r.addWidget(btn)
            wrap = QWidget()
            wrap.setObjectName("rowWrap")
            wrap.setStyleSheet("QWidget#rowWrap { background: transparent; }")
            wrap.setLayout(r)
            data_panel.body.addWidget(wrap)
        col2.addWidget(data_panel)

        # User & Role Management (Admin full CRUD; others view role summary)
        users_panel = Panel("User Accounts & Roles", "farmer")
        if self.current_user.can("manage_users"):
            u_bar = QHBoxLayout()
            add_u = QPushButton("+ Add User")
            add_u.setObjectName("primary")
            add_u.clicked.connect(self._add_user)
            edit_u = QPushButton("Edit")
            edit_u.clicked.connect(self._edit_user)
            del_u = QPushButton("Delete")
            del_u.setObjectName("danger")
            del_u.clicked.connect(self._delete_user)
            u_bar.addStretch()
            for b in (add_u, edit_u, del_u):
                u_bar.addWidget(b)
            users_panel.body.addLayout(u_bar)

            self.user_table = QTableWidget()
            self.user_table.setColumnCount(4)
            self.user_table.setHorizontalHeaderLabels(["Username", "Full Name", "Role", "Status"])
            self.user_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            self.user_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            self.user_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            self.user_table.verticalHeader().setVisible(False)
            self.user_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            self.user_table.setMinimumHeight(145)
            users_panel.body.addWidget(self.user_table)
        else:
            self.user_table = None
            info = QLabel(
                f"Signed in as <b>{self.current_user.username}</b> ({self.current_user.user_role}).<br>"
                "<span style='color:#647569;font-size:8.5pt;'>Only Administrators can create or remove user accounts.</span>"
            )
            info.setWordWrap(True)
            info.setStyleSheet("background: transparent;")
            users_panel.body.addWidget(info)
        col2.addWidget(users_panel)

        # Manager activity monitor (Admin only; Managers never see this panel)
        if self.current_user.can("view_audit"):
            mon_panel = Panel("Activity & Audit Monitor", "reports")
            mon_txt = QLabel(
                "<b>Track what every user does</b><br><span style='color:#647569;font-size:8pt;'>"
                "See who added, edited or deleted what, plus sign-ins and security events, with exact date and time.</span>"
            )
            mon_txt.setWordWrap(True)
            mon_txt.setStyleSheet("background: transparent;")
            mon_btn = QPushButton("Open Activity Log")
            mon_btn.setObjectName("primary")
            mon_btn.clicked.connect(self._open_activity_log)
            mon_row = QHBoxLayout()
            mon_row.addWidget(mon_txt, 1)
            mon_row.addWidget(mon_btn)
            mon_panel.body.addLayout(mon_row)
            col2.addWidget(mon_panel)
        col2.addStretch()

        # ==================== COLUMN 3 ====================
        col3 = QVBoxLayout()
        col3.setSpacing(12)

        # Notifications
        notif_panel = Panel("Notifications", "bell")
        self._notif_switches: dict[str, ToggleSwitch] = {}
        for key, label in (
            ("notif_tasks", "Task Reminders"),
            ("notif_harvest", "Harvest Alerts"),
            ("notif_climate", "Climate Alerts"),
            ("notif_low_stock", "Low Stock Alerts"),
            ("notif_system_updates", "System Updates"),
            ("notif_marketing", "Seasonal Farming Tips"),
        ):
            r = QHBoxLayout()
            lbl = QLabel(label)
            lbl.setStyleSheet("background: transparent; font-weight: 500;")
            sw = ToggleSwitch(self.settings.get_bool(key))
            sw.toggled.connect(lambda checked, k=key: self._toggle_notif(k, checked))
            self._notif_switches[key] = sw
            r.addWidget(lbl, 1)
            r.addWidget(sw)
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(r)
            notif_panel.body.addWidget(wrap)
        col3.addWidget(notif_panel)

        # System Information
        sys_panel = Panel("System Information", "check")
        self.sys_info_lbl = QLabel()
        self.sys_info_lbl.setStyleSheet("background: transparent; line-height: 150%;")
        sys_panel.body.addWidget(self.sys_info_lbl)
        up_box = QFrame()
        up_box.setStyleSheet("QFrame { background: #E4F8EB; border: 1px solid #C8EED6; border-radius: 10px; }")
        ul = QHBoxLayout(up_box)
        ul.setContentsMargins(10, 8, 10, 8)
        u_ic = QLabel()
        u_ic.setPixmap(make_pixmap("check", 22, "#169B46"))
        u_ic.setStyleSheet("background: transparent; border: none;")
        u_txt = QLabel("<b style='color:#14532D;'>Your system is up to date!</b><br><span style='font-size:8pt;color:#3A5A46;'>GreenGrow v2.0</span>")
        u_txt.setStyleSheet("background: transparent; border: none;")
        ul.addWidget(u_ic)
        ul.addWidget(u_txt, 1)
        sys_panel.body.addWidget(up_box)
        col3.addWidget(sys_panel)

        # Danger Zone
        danger_panel = Panel("Danger Zone", "alert", object_name="dangerPanel")
        d_note = QLabel("Session & account controls. Logging out returns to the Secure Login screen.")
        d_note.setWordWrap(True)
        d_note.setStyleSheet("color: #8C2D2D; font-size: 8.5pt; background: transparent;")
        danger_panel.body.addWidget(d_note)

        logout_btn = QPushButton("Log Out  (Sign out from GreenGrow)")
        logout_btn.setObjectName("danger")
        logout_btn.setMinimumHeight(38)
        logout_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        logout_btn.clicked.connect(self._confirm_logout)
        danger_panel.body.addWidget(logout_btn)
        col3.addWidget(danger_panel)
        col3.addStretch()

        cols.addLayout(col1, 4)
        cols.addLayout(col2, 4)
        cols.addLayout(col3, 3)
        root.addLayout(cols)

        self.refresh()

    def _change_photo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose profile photo", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if not path:
            return
        if not save_avatar(self.current_user.username, path):
            QMessageBox.warning(self, "Profile photo", "That picture could not be opened. Please choose a PNG or JPG image.")
            return
        self.settings_changed.emit()  # refreshes this page and the top-bar profile picture

    def refresh(self) -> None:
        u = self.current_user
        self.avatar_lbl.setPixmap(avatar_for_user(u, 70))
        self.name_lbl.setText(u.full_name)
        self.role_badge.set_status(u.user_role)
        self.email_lbl.setText(f"✉  {u.email or 'No email set'}")
        self.phone_lbl.setText(f"☎  {u.phone or 'No phone set'}")
        self.loc_lbl.setText(f"📍 {u.location or 'Sierra Leone'}")

        self.farm_name.setText(self.settings.get("farm_name"))
        self.farm_loc.setText(self.settings.get("farm_location"))
        self.farm_size.setText(self.settings.get("farm_size_ha"))
        self.farm_email.setText(self.settings.get("contact_email"))

        for key, box in (
            ("language", self.lang_box),
            ("timezone", self.tz_box),
            ("date_format", self.dfmt_box),
            ("time_format", self.tfmt_box),
            ("currency", self.curr_box),
            ("theme", self.theme_box),
        ):
            val = self.settings.get(key)
            if key == "language":
                val = normalize_language(val)
            idx = box.findData(val)
            if idx >= 0:
                box.setCurrentIndex(idx)

        last_str = u.last_login.strftime("%b %d, %Y %H:%M") if u.last_login else "Current session"
        self.sys_info_lbl.setText(
            f"<b>Application Version:</b> 2.0.0<br>"
            f""
            f"<b>Active Role:</b> {u.user_role}<br>"
            f"<b>Last Login:</b> {last_str}<br>"
            f"<b>Server Status:</b> <span style='color:#169B46;font-weight:700;'>● Online</span>"
        )

        if self.user_table is not None:
            users: list[User] = self.store.repo(User).all()
            self.user_table.setRowCount(len(users))
            for r, usr in enumerate(users):
                u_item = QTableWidgetItem(usr.username)
                u_item.setData(Qt.ItemDataRole.UserRole, usr.id)
                self.user_table.setItem(r, 0, u_item)
                self.user_table.setItem(r, 1, QTableWidgetItem(usr.full_name))
                self.user_table.setItem(r, 2, QTableWidgetItem(usr.user_role))
                self.user_table.setItem(r, 3, QTableWidgetItem("Active" if usr.is_active else "Disabled"))

    def _edit_profile(self) -> None:
        dlg = ProfileDialog(self.auth, self.current_user, self)
        if dlg.exec():
            self.refresh()
            self.settings_changed.emit()

    def _change_password(self) -> None:
        try:
            self.auth.change_password(
                self.current_user,
                self.cur_pw.text(),
                self.new_pw.text(),
                self.conf_pw.text(),
            )
        except Exception as exc:
            QMessageBox.warning(self, "Password not changed", str(exc))
            return
        self.cur_pw.clear()
        self.new_pw.clear()
        self.conf_pw.clear()
        QMessageBox.information(self, "Success", "Your password has been updated securely (PBKDF2-SHA256).")

    def _save_farm_settings(self) -> None:
        if not self.current_user.can("manage_settings"):
            QMessageBox.warning(self, "Access restricted", "Only Administrators can use this control.")
            return
        try:
            self.settings.save_many({
                "farm_name": self.farm_name.text().strip() or "GreenGrow Farm",
                "farm_location": self.farm_loc.text().strip(),
                "farm_size_ha": self.farm_size.text().strip() or "10",
                "contact_email": self.farm_email.text().strip(),
            })
            self.settings_changed.emit()
            QMessageBox.information(self, "Saved", "Farm settings have been saved.")
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))

    def _save_preferences(self) -> None:
        if not self.current_user.can("manage_settings"):
            QMessageBox.warning(self, "Access restricted", "Only Administrators can use this control.")
            return
        old_lang = normalize_language(self.settings.get("language"))
        new_lang = _value(self.lang_box)
        try:
            self.settings.save_many({
                "language": new_lang,
                "timezone": _value(self.tz_box),
                "date_format": _value(self.dfmt_box),
                "time_format": _value(self.tfmt_box),
                "currency": _value(self.curr_box),
                "theme": _value(self.theme_box),
            })
            self.settings_changed.emit()
            if new_lang != old_lang:
                self.language_changed.emit()  # main window reloads itself in the new language
                return
            QMessageBox.information(self, "Saved", "System preferences updated.")
        except Exception as exc:
            QMessageBox.critical(self, "Error", str(exc))

    def _toggle_notif(self, key: str, checked: bool) -> None:
        try:
            self.settings.set(key, checked)
        except Exception:
            pass

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "pic_box"):
            self._refresh_picture_preview()   # keep the preview as wide (and sharp) as the panel

    def _view_avatar(self) -> None:
        """Large view of the profile photo (or the initials badge if there is no photo)."""
        u = self.current_user
        pm = None
        f = find_avatar_file(getattr(u, "username", "") or "")
        if f is not None:
            pm = QPixmap(str(f))
        if pm is None or pm.isNull():
            pm = make_avatar(u.full_name or "GG", 360)
        ImageViewerDialog(u.full_name, pm, u.user_role, self).exec()

    # ---- Pictures (banners, sidebar picture, login background) ---------------------------------
    def _picture_slots(self) -> list[tuple[str, str, str, str | None]]:
        """(label, slot, built-in file, ...) for every picture that has no edit dialog of its own."""
        rows = [(f"Banner - {name.title()}", f"banner:{name}", BANNER_IMAGES[name], None) for name in BANNER_IMAGES]
        rows.append(("Sidebar picture", "promo", PROMO_IMAGE, None))
        rows.append(("Login background", "login", LOGIN_PHOTO, None))
        return rows

    def _build_pictures_panel(self) -> Panel:
        panel = Panel("Pictures", "leaf")
        hint = QLabel("Replace a banner, the sidebar picture or the login background with a picture from your "
                      "computer. Crop, greenhouse and field pictures are changed from their Edit buttons.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        panel.body.addWidget(hint)

        self._pic_rows = self._picture_slots()
        self.pic_box = QComboBox()
        for label, slot, _default, _ in self._pic_rows:
            self.pic_box.addItem(tr(label), slot)
        self.pic_box.currentIndexChanged.connect(self._refresh_picture_preview)
        panel.body.addWidget(self.pic_box)

        self.pic_preview = QLabel()
        self.pic_preview.setFixedHeight(120)
        self.pic_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pic_preview.setStyleSheet("background: #EEF5F0; border: 1px solid #D5E5DA; border-radius: 8px;")
        panel.body.addWidget(self.pic_preview)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.pic_replace_btn = QPushButton("Choose new image...")
        self.pic_replace_btn.setObjectName("primary")
        self.pic_replace_btn.clicked.connect(self._replace_picture)
        self.pic_reset_btn = QPushButton("Use default image")
        self.pic_reset_btn.clicked.connect(self._reset_picture)
        row.addWidget(self.pic_replace_btn)
        row.addWidget(self.pic_reset_btn)
        row.addStretch()
        panel.body.addLayout(row)
        IMAGE_BUS.changed.connect(lambda _slot: self._refresh_picture_preview())
        self._refresh_picture_preview()
        return panel

    def _refresh_picture_preview(self, *_) -> None:
        idx = self.pic_box.currentIndex()
        if idx < 0:
            return
        _label, slot, default, _ = self._pic_rows[idx]
        pm = resolve_photo(slot, default)
        self.pic_reset_btn.setEnabled(user_images.has_override(slot))
        if pm is None or pm.isNull():
            self.pic_preview.setPixmap(QPixmap())
            self.pic_preview.setText(tr("No picture"))
            return
        dpr = max(1.0, self.devicePixelRatioF())
        box_w = max(120, self.pic_preview.width() - 4)
        scaled = pm.scaled(
            int(box_w * dpr), int(116 * dpr),
            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation,
        )
        scaled.setDevicePixelRatio(dpr)
        self.pic_preview.setPixmap(scaled)

    def _replace_picture(self) -> None:
        slot = self.pic_box.currentData()
        if slot and choose_and_set_image(self, slot):
            QMessageBox.information(self, "Change image", "The picture was replaced and is saved for next time.")

    def _reset_picture(self) -> None:
        slot = self.pic_box.currentData()
        if slot:
            reset_image(slot)

    def _backup_zip(self) -> None:
        if not self.current_user.can("manage_settings"):
            QMessageBox.warning(self, "Access restricted", "Only Administrators can use this control.")
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Farm Backup", f"greengrow_backup_{stamp}.zip", "ZIP archives (*.zip)"
        )
        if not path:
            return
        try:
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
                for cls in EXPORTABLE_ENTITIES:
                    buf = io.StringIO()
                    writer = csv.writer(buf)
                    writer.writerow(cls.columns())
                    fields = cls.visible_fields()
                    for item in self.store.repo(cls).all():
                        cells = [
                            self.store.label(s.ref, getattr(item, s.name))
                            if s.kind == "ref"
                            else Entity.format_value(s, getattr(item, s.name))
                            for s in fields
                        ]
                        writer.writerow(cells + item.extra_values())
                    zf.writestr(f"{cls.TABLE}.csv", buf.getvalue())
                for pic in user_images.all_files():   # the pictures you replaced are part of the backup
                    zf.write(pic, f"user_images/{pic.name}")
            self.store.audit.record(self.current_user, "Backup", "Data", None, Path(path).name,
                                    "Full ZIP backup of all farm tables")
            QMessageBox.information(self, "Backup Complete", f"Saved backup archive to:\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Backup failed", str(exc))

    def _reload_data(self) -> None:
        try:
            self.store.load_all()
            self.settings_changed.emit()
            self.refresh()
            QMessageBox.information(self, "Reloaded", "All records refreshed from the database.")
        except Exception as exc:
            QMessageBox.critical(self, "Reload failed", str(exc))

    def _open_activity_log(self) -> None:
        if not self.current_user.can("view_audit"):
            QMessageBox.warning(self, "Access restricted", "Only Administrators can view the activity log.")
            return
        ActivityLogDialog(self.store.audit, self.current_user, self, on_refresh=self.store.load_all).exec()

    def _selected_user(self) -> User | None:
        if self.user_table is None:
            return None
        row = self.user_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select a user", "Please select a user row first.")
            return None
        uid = self.user_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        return self.store.repo(User).get(uid)

    def _add_user(self) -> None:
        dlg = UserFormDialog(self.auth, None, self)
        if dlg.exec():
            self.refresh()

    def _edit_user(self) -> None:
        usr = self._selected_user()
        if usr:
            dlg = UserFormDialog(self.auth, usr, self)
            if dlg.exec():
                self.refresh()
                self.settings_changed.emit()

    def _delete_user(self) -> None:
        usr = self._selected_user()
        if not usr:
            return
        ask = QMessageBox.question(self, "Delete User", f"Delete user '{usr.username}' ({usr.user_role})?")
        if ask != QMessageBox.StandardButton.Yes:
            return
        try:
            self.auth.delete_user(self.current_user, usr.id)
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "Cannot delete user", str(exc))

    def _confirm_logout(self) -> None:
        ask = QMessageBox.question(self, "Log Out", "Sign out of GreenGrow and return to the login screen?")
        if ask == QMessageBox.StandardButton.Yes:
            self.logout_requested.emit()
