"""Secure Login dialog matching the GreenGrow Reference Image 1 design."""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QButtonGroup,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..models import User
from .icons import LOGIN_PHOTO, draw_cover, load_photo, make_pixmap, resolve_photo

# Login page background photo (assets/images/). Replace this file name to use a different picture.
LOGIN_IMAGE = LOGIN_PHOTO


class _LoginHero(QWidget):
    """Scenic sunny farm + greenhouse + curved green ribbon backdrop for Login."""

    def __init__(self, parent=None):
        super().__init__(parent)
        # the user's own picture (Settings -> Pictures) wins over the built-in one
        self._photo = resolve_photo("login", LOGIN_IMAGE)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()

        photo = self._photo
        if photo is not None:
            draw_cover(p, photo, w, h)
            # White fade on the left so the welcome text stays readable
            fade = QLinearGradient(0, 0, w * 0.45, 0)
            fade.setColorAt(0.0, QColor(255, 255, 255, 170))
            fade.setColorAt(0.6, QColor(255, 255, 255, 70))
            fade.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(0, 0, w, h, fade)
            # Footer strip
            p.fillRect(0, h - 30, w, 30, QColor(10, 60, 30, 170))
            p.setPen(QColor("#FFFFFF"))
            p.setFont(QFont("Segoe UI", 9))
            p.drawText(QRectF(0, h - 28, w, 24), Qt.AlignmentFlag.AlignCenter, "© 2026 GreenGrow. All Rights Reserved.")
            return

        # Sunny blue sky
        sky = QLinearGradient(0, 0, 0, h * 0.65)
        sky.setColorAt(0.0, QColor("#AEE0FF"))
        sky.setColorAt(0.55, QColor("#EBF7FF"))
        sky.setColorAt(1.0, QColor("#F8FCF9"))
        p.fillRect(0, 0, w, h, sky)

        # Soft clouds
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 210))
        for cx, cy, rx, ry in ((w * 0.25, h * 0.14, 72, 22), (w * 0.56, h * 0.12, 90, 26), (w * 0.85, h * 0.18, 65, 20)):
            p.drawEllipse(QPointF(cx, cy), rx, ry)

        # Distant mountains & rolling hills
        mtn = QPainterPath()
        mtn.moveTo(0, h * 0.62)
        mtn.cubicTo(w * 0.22, h * 0.48, w * 0.40, h * 0.60, w * 0.60, h * 0.44)
        mtn.cubicTo(w * 0.78, h * 0.34, w * 0.90, h * 0.52, w, h * 0.48)
        mtn.lineTo(w, h)
        mtn.lineTo(0, h)
        mtn.closeSubpath()
        p.setBrush(QColor("#5CB85C"))
        p.drawPath(mtn)

        # Glass greenhouse in mid-ground
        gx, gy, gw, gh = w * 0.16, h * 0.46, w * 0.40, h * 0.24
        p.setBrush(QColor(235, 250, 255, 205))
        p.setPen(QPen(QColor("#1A7A42"), 1.6))
        gh_path = QPainterPath()
        gh_path.moveTo(gx, gy + gh)
        gh_path.lineTo(gx, gy + gh * 0.42)
        gh_path.lineTo(gx + gw * 0.52, gy)
        gh_path.lineTo(gx + gw, gy + gh * 0.42)
        gh_path.lineTo(gx + gw, gy + gh)
        gh_path.closeSubpath()
        p.drawPath(gh_path)
        for i in range(1, 7):
            lx = gx + gw * i / 7
            p.drawLine(QPointF(lx, gy + gh * 0.28), QPointF(lx, gy + gh))
        p.drawLine(QPointF(gx, gy + gh * 0.68), QPointF(gx + gw, gy + gh * 0.68))

        # Lush green crop field
        field_grad = QLinearGradient(0, h * 0.65, 0, h)
        field_grad.setColorAt(0.0, QColor("#7AD94C"))
        field_grad.setColorAt(0.55, QColor("#259B43"))
        field_grad.setColorAt(1.0, QColor("#115D2B"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(field_grad)
        p.drawRect(QRectF(0, h * 0.67, w, h * 0.33))

        # Subtle crop row lines
        p.setPen(QPen(QColor(255, 255, 255, 42), 2))
        for i in range(-4, 5):
            p.drawLine(QPointF(w * 0.28 + i * 24, h * 0.67), QPointF(w * 0.12 + i * 95, h))

        # Signature curved dark-green ribbon at bottom-left ("Grow Smarter, Farm Better!")
        wave = QPainterPath()
        wave.moveTo(0, h * 0.78)
        wave.cubicTo(w * 0.18, h * 0.70, w * 0.34, h * 0.85, w * 0.55, h)
        wave.lineTo(0, h)
        wave.closeSubpath()
        wgrad = QLinearGradient(0, h * 0.74, w * 0.45, h)
        wgrad.setColorAt(0.0, QColor("#168D40"))
        wgrad.setColorAt(1.0, QColor("#0B4B22"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(wgrad)
        p.drawPath(wave)

        # Bright lime highlight curve on top edge of ribbon
        rim = QPainterPath()
        rim.moveTo(0, h * 0.78)
        rim.cubicTo(w * 0.18, h * 0.70, w * 0.34, h * 0.85, w * 0.55, h)
        p.setPen(QPen(QColor("#84E23E"), 4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(rim)

        # Slogan inside wave
        p.setPen(QColor("#FFFFFF"))
        f = QFont("Georgia", 15, QFont.Weight.Bold)
        f.setItalic(True)
        p.setFont(f)
        p.drawText(QRectF(26, h * 0.80, 260, 62), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Grow Smarter,\nFarm Better!")

        # Footer copyright on right bottom
        p.setPen(QColor("#E3F7E8"))
        p.setFont(QFont("Segoe UI", 9))
        p.drawText(QRectF(w * 0.54, h - 26, w * 0.42, 20), Qt.AlignmentFlag.AlignCenter, "© 2026 GreenGrow. All Rights Reserved.")


class LoginDialog(QDialog):
    """Role-aware secure login dialog authenticating against PostgreSQL users table."""

    def __init__(self, auth_service, on_db_settings=None, remember_username: str = "", parent=None,
                 remember_role: str = "Admin"):
        super().__init__(parent)
        self.auth = auth_service
        self.on_db_settings = on_db_settings
        self.user: User | None = None
        self.switch_db_requested = False

        self.setWindowTitle("GreenGrow - Secure Login")
        # Size from the real screen: compact, never taller/wider than what is available
        _scr = (QApplication.primaryScreen().availableGeometry() if QApplication.primaryScreen() else None)
        _aw, _ah = (_scr.width(), _scr.height()) if _scr is not None else (1280, 720)
        _w = max(640, min(940, int(_aw * 0.92)))
        _h = max(440, min(560, int(_ah * 0.92)))
        self.setMinimumSize(min(860, _w), min(520, _h))
        self.resize(_w, _h)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        hero = _LoginHero(self)
        root.addWidget(hero)

        main_row = QHBoxLayout(hero)
        main_row.setContentsMargins(36, 16, 36, 22)
        main_row.setSpacing(28)

        # ---- Left Hero Column ----
        left = QVBoxLayout()
        left.setSpacing(10)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(make_pixmap("leaf", 48, "#169B46"))
        logo.setStyleSheet("background: transparent;")
        brand_txt = QLabel(
            "<span style='font-size:24pt;font-weight:800;color:#14532D;'>Green</span>"
            "<span style='font-size:24pt;font-weight:800;color:#22B854;'>Grow</span><br>"
            "<span style='font-size:9.5pt;font-weight:600;color:#1E3A2A;'>All-in-One Farm Management System</span>"
        )
        brand_txt.setStyleSheet("background: transparent;")
        brand_row.addWidget(logo)
        brand_row.addWidget(brand_txt)
        brand_row.addStretch()
        left.addLayout(brand_row)
        left.addSpacing(12)

        welcome = QLabel("Welcome Back!")
        welcome.setStyleSheet("font-size: 26pt; font-weight: 900; color: #114724; background: transparent;")
        left.addWidget(welcome)

        sub = QLabel("<i>Secure Access to Your Farm Management System</i>")
        sub.setStyleSheet("font-size: 11.5pt; font-weight: 700; color: #194A2A; background: transparent;")
        left.addWidget(sub)

        desc = QLabel("Manage your farm, monitor your crops,\nand grow your business with confidence.")
        desc.setStyleSheet("font-size: 10pt; color: #243C2E; background: transparent;")
        left.addWidget(desc)
        left.addSpacing(8)

        for feature in ("Secure & Reliable (PBKDF2-SHA256)", "Role-Based Access Control", "Built for Modern Farming"):
            frow = QHBoxLayout()
            frow.setSpacing(8)
            chk = QLabel()
            chk.setPixmap(make_pixmap("check", 18, "#169B46"))
            chk.setStyleSheet("background: transparent;")
            lbl = QLabel(feature)
            lbl.setStyleSheet("font-size: 10pt; font-weight: 600; color: #163321; background: transparent;")
            frow.addWidget(chk)
            frow.addWidget(lbl)
            frow.addStretch()
            left.addLayout(frow)

        left.addStretch()
        main_row.addLayout(left, 11)

        # ---- Right Floating Login Card ----
        card = QFrame()
        card.setObjectName("loginCard")
        card.setFixedWidth(410)
        cl = QVBoxLayout(card)
        cl.setContentsMargins(28, 16, 28, 14)
        cl.setSpacing(7)

        # Shield icon with accent lines
        shield_row = QHBoxLayout()
        line_l = QFrame()
        line_l.setFixedHeight(3)
        line_l.setStyleSheet("background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #FFFFFF, stop:1 #22B854); border: none;")
        shield = QLabel()
        shield.setPixmap(make_pixmap("shield_lock", 48, "#169B46"))
        shield.setStyleSheet("background: transparent;")
        shield.setAlignment(Qt.AlignmentFlag.AlignCenter)
        line_r = QFrame()
        line_r.setFixedHeight(3)
        line_r.setStyleSheet("background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #22B854, stop:1 #FFFFFF); border: none;")
        shield_row.addWidget(line_l, 1)
        shield_row.addWidget(shield)
        shield_row.addWidget(line_r, 1)
        cl.addLayout(shield_row)

        title = QLabel("Secure Login")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 17pt; font-weight: 800; color: #113C20; background: transparent;")
        cl.addWidget(title)

        sub_lbl = QLabel("Only authorized users can access this system")
        sub_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub_lbl.setStyleSheet("font-size: 9pt; color: #4E6356; background: transparent;")
        cl.addWidget(sub_lbl)
        
        # Role selection (Admin / Manager)
        role_caption = QLabel("Sign in as")
        role_caption.setStyleSheet("font-size: 9pt; font-weight: 700; color: #2A4032; background: transparent;")
        cl.addWidget(role_caption)
        role_row = QHBoxLayout()
        role_row.setSpacing(8)
        self.role_group = QButtonGroup(self)
        self.role_group.setExclusive(True)
        self.role_buttons: dict[str, QPushButton] = {}
        for name in ("Admin", "Manager"):
            btn = QPushButton(name)
            btn.setCheckable(True)
            btn.setMinimumHeight(34)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setAccessibleName(f"Sign in as {name}")
            btn.setStyleSheet(
                "QPushButton { background: #FAFDFB; border: 1px solid #CFE0D5; border-radius: 10px;"
                " color: #2A4032; font-size: 10pt; font-weight: 700; }"
                "QPushButton:hover { border-color: #169B46; }"
                "QPushButton:checked { background: #169B46; border-color: #169B46; color: #FFFFFF; }"
            )
            self.role_group.addButton(btn)
            self.role_buttons[name] = btn
            role_row.addWidget(btn, 1)
        self.role_buttons[remember_role if remember_role in self.role_buttons else "Admin"].setChecked(True)
        cl.addLayout(role_row)

        # Username input box
        user_box = QFrame()
        user_box.setStyleSheet("QFrame { background: #FAFDFB; border: 1px solid #CFE0D5; border-radius: 10px; }")
        ul = QHBoxLayout(user_box)
        ul.setContentsMargins(10, 4, 10, 4)
        u_ic = QLabel()
        u_ic.setPixmap(make_pixmap("worker", 20, "#169B46"))
        u_ic.setStyleSheet("background: transparent; border: none;")
        self.username_edit = QLineEdit(remember_username)
        self.username_edit.setPlaceholderText("Enter your username or email")
        self.username_edit.setAccessibleName("Username or email")
        self.username_edit.setStyleSheet("border: none; background: transparent; padding: 4px 4px; font-size: 10pt;")
        ul.addWidget(u_ic)
        ul.addWidget(self.username_edit, 1)
        cl.addWidget(user_box)

        # Password input box with show/hide toggle
        pw_box = QFrame()
        pw_box.setStyleSheet("QFrame { background: #FAFDFB; border: 1px solid #CFE0D5; border-radius: 10px; }")
        pl = QHBoxLayout(pw_box)
        pl.setContentsMargins(10, 4, 8, 4)
        p_ic = QLabel()
        p_ic.setPixmap(make_pixmap("lock", 20, "#169B46"))
        p_ic.setStyleSheet("background: transparent; border: none;")
        self.password_edit = QLineEdit()
        self.password_edit.setPlaceholderText("Enter your password")
        self.password_edit.setAccessibleName("Password")
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setStyleSheet("border: none; background: transparent; padding: 4px 4px; font-size: 10pt;")
        self.password_edit.returnPressed.connect(self._attempt_login)

        self._show_pw = False
        self.eye_btn = QPushButton("Show")
        self.eye_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.eye_btn.setStyleSheet(
            "QPushButton { border: none; background: transparent; color: #5C7264; font-size: 8.5pt; padding: 4px 6px; }"
            "QPushButton:hover { color: #169B46; }"
        )
        self.eye_btn.clicked.connect(self._toggle_pw)
        pl.addWidget(p_ic)
        pl.addWidget(self.password_edit, 1)
        pl.addWidget(self.eye_btn)
        cl.addWidget(pw_box)

        # Remember me + Forgot password
        opt_row = QHBoxLayout()
        self.remember_chk = QCheckBox("Remember Me")
        self.remember_chk.setChecked(bool(remember_username))
        self.remember_chk.setStyleSheet("background: transparent; color: #2A4032;")
        forgot_btn = QPushButton("Forgot Password?")
        forgot_btn.setObjectName("linkBtn")
        forgot_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        forgot_btn.clicked.connect(self._forgot_password)
        opt_row.addWidget(self.remember_chk)
        opt_row.addStretch()
        opt_row.addWidget(forgot_btn)
        cl.addLayout(opt_row)

        # Error banner
        self.error_lbl = QLabel("")
        self.error_lbl.setWordWrap(True)
        self.error_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error_lbl.setStyleSheet("color: #C93636; font-size: 8.5pt; font-weight: 600; background: transparent;")
        # The slot is always present and never changes size: an error only fills it with text, so nothing else
        # on the card (including "Authorized Users Only") moves, resizes or overlaps when an error appears.
        self.error_lbl.setFixedHeight(22)
        self.error_lbl.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        cl.addWidget(self.error_lbl)

        # Sign In Button
        self.sign_in_btn = QPushButton("→   Sign In")
        self.sign_in_btn.setObjectName("primary")
        self.sign_in_btn.setDefault(True)
        self.sign_in_btn.setMinimumHeight(40)
        self.sign_in_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sign_in_btn.setStyleSheet(
            "QPushButton#primary { border-radius: 10px; font-size: 11.5pt; font-weight: 800; }"
        )
        self.sign_in_btn.clicked.connect(self._attempt_login)
        cl.addWidget(self.sign_in_btn)

        # Protected notice
        prot = QLabel("✔  Your data is protected and secure")
        prot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        prot.setStyleSheet("color: #2E5A3E; font-size: 8.5pt; font-weight: 600; background: transparent;")
        cl.addWidget(prot)

        # Authorized Users Only pill
        auth_box = QFrame()
        auth_box.setStyleSheet("QFrame { background: #E4F8EB; border: 1px solid #C8EED6; border-radius: 10px; }")
        al = QHBoxLayout(auth_box)
        al.setContentsMargins(12, 5, 12, 5)
        a_ic = QLabel()
        a_ic.setPixmap(make_pixmap("worker", 24, "#169B46"))
        a_ic.setStyleSheet("background: transparent; border: none;")
        a_txt = QLabel(
            "<b style='color:#14532D;'>Authorized Users Only</b><br>"
            "<span style='font-size:8pt;color:#3A5A46;'>Contact your administrator if you need access.</span>"
        )
        a_txt.setWordWrap(True)
        a_txt.setStyleSheet("background: transparent; border: none;")
        al.addWidget(a_ic)
        al.addWidget(a_txt, 1)
        cl.addWidget(auth_box)

        if on_db_settings is not None:
            db_btn = QPushButton("PostgreSQL Connection Settings...")
            db_btn.setObjectName("linkBtn")
            db_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            db_btn.clicked.connect(self._request_db_settings)
            cl.addWidget(db_btn, 0, Qt.AlignmentFlag.AlignCenter)

        main_row.addWidget(card, 0, Qt.AlignmentFlag.AlignVCenter)

        if remember_username:
            self.password_edit.setFocus()
        else:
            self.username_edit.setFocus()

    def selected_role(self) -> str:
        return "Manager" if self.role_buttons["Manager"].isChecked() else "Admin"

    def _toggle_pw(self) -> None:
        self._show_pw = not self._show_pw
        self.password_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if self._show_pw else QLineEdit.EchoMode.Password
        )
        self.eye_btn.setText("Hide" if self._show_pw else "Show")

    def _forgot_password(self) -> None:
        QMessageBox.information(
            self,
            "Password Reset",
            "Please contact your GreenGrow Administrator to reset your password."
        )

    def _request_db_settings(self) -> None:
        self.switch_db_requested = True
        self.reject()

    def _attempt_login(self) -> None:
        self.error_lbl.setText("")
        try:
            self.user = self.auth.authenticate(
                self.username_edit.text(), self.password_edit.text(), self.selected_role()
            )
        except ValueError as exc:
            self.error_lbl.setText(str(exc))
            self.password_edit.selectAll()
            self.password_edit.setFocus()
            return
        self.accept()
