"""GreenGrow - All-in-One Farm Management System.  Run:  python main.py"""
from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication, QDialog

from app.data.database import Database, DatabaseConfig
from app.data.repository import Store
from app.services.auth import AuthService
from app.ui.connection import ConnectionDialog
from app.ui.login import LoginDialog
from app.ui.main_window import MainWindow
from app.services.i18n import set_language
from app.services.settings import SettingsService
from app.ui import i18n_qt
from app.ui.theme import STYLE
from app.ui.smooth import install_app_smooth_scrolling


def connect(config: DatabaseConfig, force_dialog: bool = False):
    """Return (store, config) or (None, config) if cancelled. Loops until connected."""
    message = ""
    first = True
    while True:
        if force_dialog or not first or not DatabaseConfig.load().password:
            dlg = ConnectionDialog(config, message)
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return None, config
            config = dlg.config
            force_dialog = False
        first = False
        try:
            db = Database(config)
            db.connect()
            store = Store(db)
            store.load_all()
            return store, config
        except Exception as exc:
            message = f"Could not start: {exc}\nIf tables are missing, click 'Create tables'."


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    install_app_smooth_scrolling(app)
    i18n_qt.install(app)

    config = DatabaseConfig.load()
    store, config = connect(config)
    if store is None:
        return 0

    def apply_language() -> None:
        set_language(SettingsService(store).get("language"))
        i18n_qt.apply_locale(app)

    apply_language()
    remembered_username = ""
    remembered_role = "Admin"

    while True:
        auth = AuthService(store)
        store.audit.ensure_table()
        try:
            auth.ensure_default_users()
        except Exception:
            pass

        login_dlg = LoginDialog(auth, on_db_settings=None, remember_username=remembered_username, remember_role=remembered_role)
        result = login_dlg.exec()
        if login_dlg.switch_db_requested:
            new_store, config = connect(config, force_dialog=True)
            if new_store is not None:
                store.db.close()
                store = new_store
            continue
        if result != QDialog.DialogCode.Accepted or login_dlg.user is None:
            break

        remembered_username = login_dlg.user.username if login_dlg.remember_chk.isChecked() else ""
        remembered_role = login_dlg.selected_role()

        logged_out = {"value": False}
        switch_db = {"value": False}

        window = MainWindow(store, auth, login_dlg.user)
        window.logout_requested.connect(lambda: logged_out.__setitem__("value", True))
        relang = {"value": False}
        window.language_changed.connect(lambda: (relang.__setitem__("value", True), window.close()))
        window.show()
        app.exec()

        if relang["value"]:  # language switched in Settings: reopen the app in the new language, same user
            apply_language()
            remembered_username = login_dlg.user.username
            auto_user = login_dlg.user
            while True:
                window = MainWindow(store, auth, auto_user, announce_login=False)
                window.logout_requested.connect(lambda: logged_out.__setitem__("value", True))
                relang["value"] = False
                window.language_changed.connect(lambda: (relang.__setitem__("value", True), window.close()))
                window.navigate_by_name("Settings")
                window.show()
                app.exec()
                if not relang["value"]:
                    break
                apply_language()

        if switch_db["value"]:
            new_store, config = connect(config, force_dialog=True)
            if new_store is not None:
                store.db.close()
                store = new_store
            continue
        if not logged_out["value"]:
            break

    store.db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
