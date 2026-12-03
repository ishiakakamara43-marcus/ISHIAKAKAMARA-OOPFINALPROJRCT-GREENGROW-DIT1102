"""Main window: 14-item icon sidebar, top bar with alerts & user menu, and stacked pages."""
from __future__ import annotations

from datetime import date

from PyQt6.QtCore import QEvent, QPoint, QSize, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QDialog,
    QMainWindow,
    QScrollArea,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
    QApplication,
)

from ..models import (
    CalendarEvent,
    ClimateReading,
    Crop,
    Expense,
    FarmField,
    Farmer,
    Greenhouse,
    Harvest,
    InventoryItem,
    Task,
    User,
    Worker,
)
from ..services.alert_center import AlertCenter
from ..services.audit import severity
from ..services.settings import SettingsService
from .audit_dialog import ActivityLogDialog
from .notification_center import AlertsDialog
from .notify import NotificationToast
from .queue_service import QueueRetryService
from .analytics_pages import FinancePage, ReportsPage
from .calendar_page import CalendarPage
from .chatbox import ChatAssistant
from .dashboard import Dashboard
from .dialogs import save_entity
from .icons import PromoCard, avatar_for_user, make_avatar, make_icon, make_pixmap, set_image_editing
from .smooth import install_smooth_scrolling, switch_page
from .inventory_page import InventoryPage
from .pages import (
    ClimatePage,
    CropsPage,
    EntityPage,
    FarmersPage,
    FieldsPage,
    GreenhousesPage,
    HarvestPage,
    TasksPage,
    WorkersPage,
)
from .settings_page import SettingsPage

NAV = [
    ("Dashboard", "dashboard", "Search crops, greenhouses, tasks, inventory, reports..."),
    ("Greenhouses", "greenhouse", "Search greenhouses, codes, crops..."),
    ("Fields", "field", "Search fields, soil types, status..."),
    ("Crops & Varieties", "crop", "Search crops, varieties, locations..."),
    ("Tasks", "task", "Search tasks, categories, workers..."),
    ("Harvest", "harvest", "Search harvests, crops, grades..."),
    ("Climate Monitoring", "climate", "Search climate readings, greenhouses..."),
    ("Inventory", "inventory", "Search inventory items, categories..."),
    ("Workers", "worker", "Search workers, roles, status..."),
    ("Farmers", "farmer", "Search farmers, farms, locations..."),
    ("Finance", "finance", "Search transactions, categories, descriptions..."),
    ("Reports & Analytics", "reports", "Search reports and analytics..."),
    ("Calendar", "calendar", "Search events, schedules, locations..."),
    ("Settings", "settings", "Search settings and preferences..."),
]


class MainWindow(QMainWindow):
    logout_requested = pyqtSignal()
    language_changed = pyqtSignal()

    def __init__(self, store, auth_service, current_user: User, announce_login: bool = True):
        super().__init__()
        self._silent_close = False
        self.store = store
        self.auth = auth_service
        self.current_user = current_user
        self.settings = SettingsService(store)
        store.actor = current_user                      # repository checks permissions + logs Manager activity
        if announce_login:
            store.audit.record(current_user, "Login", "Session", current_user.id, current_user.username,
                               f"Signed in as {current_user.user_role}")
        set_image_editing(current_user.can("edit"))  # shows the 'Change image' buttons on banners

        self.setWindowTitle("GreenGrow - All-in-One Farm Management System")
        self.resize(1380, 840)

        # ==================== LEFT SIDEBAR ====================
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(240)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(8)
        logo = QLabel()
        logo.setPixmap(make_pixmap("leaf", 34, "#169B46"))
        logo.setStyleSheet("background: transparent;")
        brand_txt = QLabel(
            "<span style='font-size:16pt;font-weight:800;color:#14532D;'>Green</span>"
            "<span style='font-size:16pt;font-weight:800;color:#22B854;'>Grow</span><br>"
            "<span style='font-size:6.8pt;color:#5C6F62;'>All-in-One Farm Management System</span>"
        )
        brand_txt.setStyleSheet("background: transparent;")
        brand_row.addWidget(logo)
        brand_row.addWidget(brand_txt, 1)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setAccessibleName("Main navigation")
        self.nav.setIconSize(QSize(18, 18))
        for label, icon_name, _ in NAV:
            item = QListWidgetItem(make_icon(icon_name, 18, "#169B46"), label)
            self.nav.addItem(item)

        promo = PromoCard()

        sl = QVBoxLayout(side)
        sl.setContentsMargins(10, 14, 10, 12)
        sl.setSpacing(8)
        sl.addLayout(brand_row)
        sl.addWidget(self.nav, 1)
        sl.addWidget(promo)

        # ==================== STACKED PAGES ====================
        self.pages = QStackedWidget()
        self._refreshables = []
        self._dirty: set[int] = set()      # pages whose data changed while they were hidden (redrawn when shown)

        self.dashboard = Dashboard(store, self.settings, current_user, self.open_dialog)
        self.dashboard.navigate_to.connect(self.navigate_by_name)
        self.dashboard.data_changed.connect(self.refresh_all)
        self._add_page(self.dashboard)

        for page in (
            GreenhousesPage(store, Greenhouse, self.settings, current_user),
            FieldsPage(store, FarmField, self.settings, current_user),
            CropsPage(store, Crop, self.settings, current_user),
            TasksPage(store, Task, self.settings, current_user),
            HarvestPage(store, Harvest, self.settings, current_user),
            ClimatePage(store, ClimateReading, self.settings, current_user),
            InventoryPage(store, self.settings, current_user),
            WorkersPage(store, Worker, self.settings, current_user),
            FarmersPage(store, Farmer, self.settings, current_user),
            FinancePage(store, self.settings, current_user),
            ReportsPage(store, self.settings, current_user=current_user),
            CalendarPage(store, current_user),
            SettingsPage(store, auth_service, self.settings, current_user),
        ):
            if hasattr(page, "changed"):
                page.changed.connect(self.refresh_all)
            if isinstance(page, SettingsPage):
                page.settings_changed.connect(self._on_settings_changed)
                page.logout_requested.connect(self._trigger_logout)
                page.language_changed.connect(self._on_language_changed)
            self._add_page(page)

        # ==================== TOP BAR ====================
        top = QFrame()
        top.setObjectName("topbar")
        self.search = QLineEdit()
        self.search.setObjectName("globalSearch")
        self.search.setPlaceholderText(NAV[0][2])
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName("Global search")
        self.search.textChanged.connect(self.global_search)
        self.search.returnPressed.connect(self._open_first_search_result)
        self.search.installEventFilter(self)

        self.lang_btn = QPushButton("🌐 " + self.settings.get("language"))
        self.lang_btn.setObjectName("topPill")
        self.lang_btn.setEnabled(False)

        self.activity_btn = QPushButton("Activity")
        self.activity_btn.setObjectName("topPill")
        self.activity_btn.setIcon(make_icon("clock", 16, "#14532D"))
        self.activity_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.activity_btn.setToolTip("Who did what and when: activity notifications and audit log")
        self.activity_btn.clicked.connect(self._open_activity)

        self.notif_btn = QPushButton("Alerts")
        self.notif_btn.setObjectName("topPill")
        self.notif_btn.setIcon(make_icon("bell", 16, "#14532D"))
        self.notif_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.notif_btn.clicked.connect(self._show_alerts)

        self.user_btn = QPushButton()
        self.user_btn.setObjectName("topPill")
        self.user_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._build_user_menu()

        tl = QHBoxLayout(top)
        tl.setContentsMargins(16, 8, 16, 8)
        tl.setSpacing(10)
        tl.addWidget(self.search, 3)
        tl.addStretch(1)
        tl.addWidget(self.lang_btn)
        tl.addWidget(self.activity_btn)
        tl.addWidget(self.notif_btn)
        tl.addWidget(self.user_btn)

        # ==================== ROOT ASSEMBLY ====================
        right = QWidget()
        right.setObjectName("root")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(0)
        rl.addWidget(top)
        rl.addWidget(self.pages, 1)

        root = QWidget()
        root.setObjectName("root")
        hl = QHBoxLayout(root)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)
        hl.addWidget(side)
        hl.addWidget(right, 1)
        self.setCentralWidget(root)
        try:                                          # floating AI chatbox (overlay; changes no existing layout)
            self.chat_assistant = ChatAssistant(root, store, current_user)
        except Exception:
            import traceback
            traceback.print_exc()
        self._build_search_results(root)
        for page in self._refreshables:          # typing in a page's own search box is mirrored in the top bar
            edit = self._page_edit(page)
            if edit is not None:
                edit.textChanged.connect(lambda text, p=page: self._mirror_page_search(p, text))

        self.nav.currentRowChanged.connect(self._on_nav_changed)
        self.nav.setCurrentRow(0)
        self._update_user_header()
        self._update_alert_badge()
        self._update_status_bar()

        # Instant notifications: toast for new activity + unread badge (Administrators see everyone's activity)
        self.toast = NotificationToast(self)
        self._last_audit_id = store.audit.latest_id()
        store.audit.listeners.append(self._on_audit_event)
        self._update_activity_badge()

        # Live sync: keep every chart in step with the database (see Store.sync)
        self._last_day = date.today()
        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(self.SYNC_INTERVAL_MS)
        self._sync_timer.timeout.connect(self._poll_database)
        self._sync_timer.start()

        # Queued e-mail / WhatsApp messages: keep retrying until delivered (see app/services/message_queue.py)
        self._queue_service = QueueRetryService(self.store.db, self)
        self._queue_service.start()

    SYNC_INTERVAL_MS = 3000

    # ---- activity notifications ------------------------------------------------------------
    def _on_language_changed(self) -> None:
        self._silent_close = True               # reopening in a new language is not a sign-out
        self.language_changed.emit()

    def _on_audit_event(self, entry: dict) -> None:
        """Called right after this session saved an audit row: alert at once for important actions."""
        if entry.get("actor_username") == self.current_user.username and severity(entry) == "important":
            self.toast.push(entry)
        self._update_activity_badge()

    def _poll_notifications(self) -> None:
        """Administrators: show a toast within seconds for what other users did (from any computer)."""
        if not self.current_user.can("view_audit"):
            return
        try:
            rows = self.store.audit.new_since(self.current_user, self._last_audit_id)
        except Exception:
            return
        for row in rows:
            self._last_audit_id = max(self._last_audit_id, int(row["id"]))
            if row["actor_username"] != self.current_user.username:
                self.toast.push(row)
        if rows:
            self._update_activity_badge()

    def _update_activity_badge(self) -> None:
        n = self.store.audit.unread_count(self.current_user)
        self.activity_btn.setText(f" {n} New" if n else " Activity")

    def _open_activity(self) -> None:
        ActivityLogDialog(self.store.audit, self.current_user, self, on_refresh=self._reload_everything).exec()
        self.toast.hide()
        self._update_activity_badge()

    def _reload_everything(self) -> None:
        """Activity log 'Refresh': re-read every table from PostgreSQL and redraw all pages with the latest data."""
        self.store.load_all()
        self._redraw_pages()
        self._update_activity_badge()

    def _poll_database(self) -> None:
        """Pick up rows added/edited/deleted elsewhere (or by cascades) and redraw all charts."""
        self._poll_notifications()
        if QApplication.activeModalWidget() is not None:
            return                       # don't rebuild pages under an open dialog; try next tick
        try:
            changed = self.store.sync()
        except Exception:
            return                       # database briefly unreachable: keep what is shown
        today = date.today()
        new_day = today != self._last_day   # overdue/progress/"today" figures depend on the date
        self._last_day = today
        if changed or new_day:
            self._redraw_pages()

    def closeEvent(self, event) -> None:
        self._sync_timer.stop()
        self._queue_service.stop()
        if self._on_audit_event in self.store.audit.listeners:
            self.store.audit.listeners.remove(self._on_audit_event)
        if self.store.actor is self.current_user:
            if not self._silent_close:
                self.store.audit.record(self.current_user, "Logout", "Session", self.current_user.id,
                                        self.current_user.username, "Window closed / signed out")
            self.store.actor = None
        super().closeEvent(event)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        for page in self._refreshables:
            install_smooth_scrolling(page)

    def _add_page(self, page: QWidget) -> None:
        self.pages.addWidget(page)
        self._refreshables.append(page)

    def _build_user_menu(self) -> None:
        menu = QMenu(self)
        act_settings = QAction("Account & Settings", self)
        act_settings.triggered.connect(lambda: self.navigate_by_name("Settings"))
        act_logout = QAction("Log Out", self)
        act_logout.triggered.connect(self._trigger_logout)
        menu.addAction(act_settings)
        menu.addSeparator()
        menu.addAction(act_logout)
        self.user_btn.setMenu(menu)

    def _update_user_header(self) -> None:
        u = self.current_user
        self.user_btn.setIcon(QIcon(avatar_for_user(u, 24)))
        self.user_btn.setText(f"  {u.full_name} ({u.user_role}) ▾")

    def _update_status_bar(self) -> None:
        farm = self.settings.get("farm_name")
        self.statusBar().showMessage(
            f"{farm}  ·  Signed in as {self.current_user.full_name} ({self.current_user.user_role})  ·  "
            "Connected · Your data stays on your own database"
        )

    # ---- Alerts (notifications) -------------------------------------------------
    def _dismissed_alerts(self) -> set[str]:
        raw = self.store.get_setting("dismissed_alerts", "") or ""
        return {k for k in raw.split("|") if k}

    def _save_dismissed(self, keys: set[str]) -> None:
        self.store.set_setting("dismissed_alerts", "|".join(sorted(keys)))

    def _collect_alerts(self) -> list[tuple[str, str]]:
        """All current alerts as (unique key, text), without the ones the user deleted."""
        found: list[tuple[str, str]] = []
        for i in self.store.repo(InventoryItem).all():
            if i.is_low_stock():
                found.append((f"stock:{getattr(i, 'id', i.name)}", f"Low Stock: {i.name} ({i.quantity:g} {i.unit} left)"))
        for t in self.store.repo(Task).all():
            if t.status != "Done" and t.due_date <= date.today():
                found.append((f"task:{getattr(t, 'id', t.title)}", f"Task Due: {t.title} ({t.due_date:%d %b})"))
        for e in self.store.repo(CalendarEvent).all():
            if e.is_overdue():
                found.append((f"event:{getattr(e, 'id', e.title)}", f"Overdue Event: {e.title} ({e.event_date:%d %b})"))
        gone = self._dismissed_alerts()
        return [(k, txt) for k, txt in found if k not in gone]

    def _alert_center(self) -> AlertCenter:
        if getattr(self, "_alert_center_obj", None) is None:
            self._alert_center_obj = AlertCenter(self.store, self.current_user.username)
        return self._alert_center_obj

    def _update_alert_badge(self) -> None:
        try:
            total = self._alert_center().unread_count()      # alerts not yet opened (kept / read ones are not counted)
        except Exception:
            total = 0
        self.notif_btn.setText(f" {total} Alerts" if total else " Alerts")

    def _show_alerts(self) -> None:
        try:
            center = self._alert_center()
            center.reload()
            dlg = AlertsDialog(center, self, on_change=self._update_alert_badge)
        except Exception as exc:
            QMessageBox.warning(self, "GreenGrow Alerts", f"Notifications could not be opened: {exc}")
            return
        dlg.exec()
        self._update_alert_badge()
        if dlg.goto:
            self.navigate_by_name(dlg.goto)             # "Go to ..." opens the page that holds the record

    def _on_nav_changed(self, row: int) -> None:
        if 0 <= row < len(NAV):
            page = self.pages.widget(row)
            self._hide_search_results()
            self._reset_page_search(page)      # the search box is emptied below, so the page must not stay filtered
            if row in self._dirty and hasattr(page, "refresh"):
                self._dirty.discard(row)
                page.refresh()                 # bring the page up to date before it is shown
            switch_page(self.pages, row)
            self.search.blockSignals(True)
            self.search.clear()
            self.search.setPlaceholderText(NAV[row][2])
            self.search.blockSignals(False)
            # Update sidebar icon tint (white on selected, green on unselected)
            for i, (_, ic_name, _) in enumerate(NAV):
                self.nav.item(i).setIcon(make_icon(ic_name, 18, "#FFFFFF" if i == row else "#169B46"))

    def navigate_by_name(self, name: str) -> None:
        for i, (label, _, _) in enumerate(NAV):
            if label == name:
                self.nav.setCurrentRow(i)
                return

    # ------------------------------------------------------------------ search
    # Modules the top search bar can look through when the open page has no table of its own
    # (Dashboard, Reports & Analytics, Settings): (record class, sidebar page that shows it).
    _SEARCH_SOURCES = (
        (Crop, "Crops & Varieties"), (Greenhouse, "Greenhouses"), (FarmField, "Fields"), (Task, "Tasks"),
        (Harvest, "Harvest"), (ClimateReading, "Climate Monitoring"), (InventoryItem, "Inventory"),
        (Worker, "Workers"), (Farmer, "Farmers"), (Expense, "Finance"), (CalendarEvent, "Calendar"),
    )

    @staticmethod
    def _page_edit(page):
        """The page's own search box, if it has one (Workers, Farmers, Crops ... Inventory, Finance)."""
        for name in ("search", "search_edit"):
            edit = getattr(page, name, None)
            if isinstance(edit, QLineEdit):
                return edit
        return None

    def _mirror_page_search(self, page, text: str) -> None:
        """Typing in a page's own search box also shows that text in the top bar (and vice versa)."""
        if page is self.pages.currentWidget() and self.search.text() != text:
            self.search.blockSignals(True)
            self.search.setText(text)
            self.search.blockSignals(False)

    def _reset_page_search(self, page) -> None:
        edit = self._page_edit(page)
        if edit is not None:
            if edit.text():
                edit.clear()
        elif hasattr(page, "set_filter") and (getattr(page, "_search", "") or getattr(page, "_filter", "")):
            page.set_filter("")

    def global_search(self, text: str) -> None:
        page = self.pages.currentWidget()
        edit = self._page_edit(page)
        if edit is not None:
            self._hide_search_results()
            if edit.text() != text:
                edit.setText(text)               # the page filters itself as the text changes
        elif hasattr(page, "set_filter"):
            self._hide_search_results()
            page.set_filter(text)
        else:
            self._show_search_results(text)      # Dashboard / Reports / Settings: list matches from every module

    def _build_search_results(self, parent: QWidget) -> None:
        self._results = QListWidget(parent)
        self._results.setObjectName("searchResults")
        self._results.setFocusPolicy(Qt.FocusPolicy.NoFocus)      # clicking a result must not take focus from the search box
        self._results.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._results.setStyleSheet(
            "QListWidget#searchResults { background: #FFFFFF; border: 1px solid #BFD9C8; border-radius: 8px; padding: 3px; }"
            "QListWidget#searchResults::item { padding: 6px 10px; color: #1B2D21; }"
            "QListWidget#searchResults::item:hover, QListWidget#searchResults::item:selected "
            "{ background: #E7F5EC; color: #14532D; }"
        )
        self._results.itemClicked.connect(self._open_search_result)
        self._results.hide()

    def _hide_search_results(self) -> None:
        results = getattr(self, "_results", None)
        if results is not None:
            results.hide()

    def _show_search_results(self, text: str) -> None:
        text = (text or "").strip()
        if not text:
            self._hide_search_results()
            return
        self._results.clear()
        shown = 0
        for cls, module in self._SEARCH_SOURCES:
            try:
                matches = self.store.repo(cls).search(text)
            except Exception:
                continue                                           # one unreadable table must not break the others
            for rec in matches[:5]:
                try:
                    label = rec.summary()
                except Exception:
                    continue
                item = QListWidgetItem(f"{label}   ·   {module}")
                item.setData(Qt.ItemDataRole.UserRole, module)
                self._results.addItem(item)
                shown += 1
            if len(matches) > 5:
                more = QListWidgetItem(f"+ {len(matches) - 5} more in {module}")
                more.setData(Qt.ItemDataRole.UserRole, module)
                self._results.addItem(more)
        if not shown:
            none = QListWidgetItem(f"No matches for \"{text}\"")
            none.setFlags(Qt.ItemFlag.NoItemFlags)
            self._results.addItem(none)
        row_h = max(26, self._results.sizeHintForRow(0))
        width = max(self.search.width(), 360)
        self._results.setFixedSize(width, min(self._results.count(), 9) * row_h + 10)
        pos = self.search.mapTo(self._results.parentWidget(), QPoint(0, self.search.height() + 2))
        self._results.move(pos)
        self._results.show()
        self._results.raise_()

    def _open_search_result(self, item) -> None:
        module = item.data(Qt.ItemDataRole.UserRole)
        if not module:
            return
        text = self.search.text()
        self._hide_search_results()
        self.navigate_by_name(module)                     # opens the module (which empties the search box) ...
        self.search.setText(text)                         # ... then filters it by what was typed

    def _open_first_search_result(self) -> None:
        results = getattr(self, "_results", None)
        if results is not None and results.isVisible() and results.count():
            self._open_search_result(results.item(0))

    def eventFilter(self, obj, event):  # noqa: N802 (Qt API)
        if obj is self.search and event.type() == QEvent.Type.FocusOut:
            QTimer.singleShot(200, self._hide_search_results)
        return super().eventFilter(obj, event)

    def open_dialog(self, cls) -> None:
        if not self.current_user.can("create"):
            QMessageBox.warning(self, "Access restricted", f"Role '{self.current_user.user_role}' cannot create records.")
            return
        if save_entity(self, self.store, cls):
            self.refresh_all()

    def _on_settings_changed(self) -> None:
        self._update_user_header()
        self._update_status_bar()
        self.refresh_all()

    def _trigger_logout(self) -> None:
        self.logout_requested.emit()
        self.close()

    def refresh_all(self) -> None:
        """Called after every add / edit / delete: re-read the database, then redraw everything."""
        try:
            self.store.sync()            # also catches cascades (e.g. deleting a crop removes its harvests)
        except Exception:
            pass
        self._redraw_pages()

    def _redraw_pages(self) -> None:
        """Redraw the visible page now; hidden pages are redrawn the moment they are opened (no lag)."""
        current = self.pages.currentIndex()
        for i, page in enumerate(self._refreshables):
            if hasattr(page, "refresh"):
                if i == current:
                    page.refresh()
                    self._dirty.discard(i)
                else:
                    self._dirty.add(i)
            install_smooth_scrolling(page)
        self._update_alert_badge()
