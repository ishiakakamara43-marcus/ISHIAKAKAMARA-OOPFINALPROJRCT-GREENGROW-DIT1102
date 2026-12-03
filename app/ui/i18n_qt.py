"""Qt glue for the English/French switch.

``install(app)`` adds one application-wide event filter.  Whenever a widget is about to be shown or painted
and French is active, its visible text (labels, buttons, placeholders, tooltips, table headers and cells,
navigation list, dialog titles...) is passed through ``tr()``.  Because this runs on every (re)paint, text that
pages rebuild later - counters, KPI subtitles, dialogs, message boxes - is translated too, without touching
the page code.  Database values are never modified: only what is displayed.
"""
from __future__ import annotations

from PyQt6.QtCore import QEvent, QLibraryInfo, QLocale, QObject, Qt, QTranslator
from PyQt6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QGroupBox,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QTableWidget,
    QWidget,
)

from ..services.i18n import is_french, tr

_KEY = "_tr_out"          # remembers what we wrote, so a translated text is never translated twice
_ROLE = int(Qt.ItemDataRole.UserRole) + 77
_WATCHED = (QEvent.Type.Show, QEvent.Type.Paint, QEvent.Type.ToolTip)
_MAX_CELLS = 6000


def _set_prop(obj, getter: str, setter: str, key: str) -> None:
    cur = getattr(obj, getter)()
    if not cur or obj.property(key) == cur:
        return
    new = tr(cur)
    if new != cur:
        getattr(obj, setter)(new)
        obj.setProperty(key, new)


def _fix_item(item) -> None:
    if item is None:
        return
    cur = item.text()
    if not cur or item.data(_ROLE) == cur:
        return
    new = tr(cur)
    if new != cur:
        item.setText(new)
        item.setData(_ROLE, new)


def _fix_table(table: QTableWidget) -> None:
    cols, rows = table.columnCount(), table.rowCount()
    for c in range(cols):
        _fix_item(table.horizontalHeaderItem(c))
    if rows * cols > _MAX_CELLS:
        return
    for r in range(rows):
        for c in range(cols):
            _fix_item(table.item(r, c))


def _fix_list(lst: QListWidget) -> None:
    for i in range(lst.count()):
        _fix_item(lst.item(i))


def translate_widget(obj) -> None:
    """Translate one widget (what it displays itself, not its children)."""
    if not isinstance(obj, QWidget):
        return
    if isinstance(obj, QLabel):
        _set_prop(obj, "text", "setText", _KEY)
    elif isinstance(obj, QAbstractButton):
        _set_prop(obj, "text", "setText", _KEY)
    elif isinstance(obj, QLineEdit):
        _set_prop(obj, "placeholderText", "setPlaceholderText", _KEY)
    elif isinstance(obj, QGroupBox):
        _set_prop(obj, "title", "setTitle", _KEY)
    elif isinstance(obj, QTableWidget):
        _fix_table(obj)
    elif isinstance(obj, QListWidget):
        _fix_list(obj)
    parent = obj.parentWidget()
    # table / list contents are painted by their viewport and header
    if isinstance(parent, QTableWidget) and (obj is parent.viewport() or isinstance(obj, QHeaderView)):
        _fix_table(parent)
    elif isinstance(parent, QListWidget) and obj is parent.viewport():
        _fix_list(parent)
    if obj.isWindow():
        _set_prop(obj, "windowTitle", "setWindowTitle", "_tr_title")
    _set_prop(obj, "toolTip", "setToolTip", "_tr_tip")


class _Translator(QObject):
    def eventFilter(self, obj, event):  # noqa: N802 (Qt API)
        if is_french() and event.type() in _WATCHED:
            try:
                translate_widget(obj)
            except RuntimeError:  # widget deleted while the event was in flight
                pass
        return False


_installed: list[QObject] = []
_qt_translators: list[QTranslator] = []


def install(app: QApplication) -> None:
    """Call once after creating QApplication (safe to call again)."""
    if _installed:
        return
    flt = _Translator(app)
    app.installEventFilter(flt)
    _installed.append(flt)


def apply_locale(app: QApplication) -> None:
    """Make Qt's own texts (calendar pop-ups, context menus, standard buttons) follow the chosen language."""
    for t in _qt_translators:
        app.removeTranslator(t)
    _qt_translators.clear()
    if is_french():
        QLocale.setDefault(QLocale(QLocale.Language.French, QLocale.Country.France))
        path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        for name in ("qtbase_fr", "qt_fr"):  # best effort: only present when Qt ships the .qm files
            t = QTranslator(app)
            if t.load(name, path):
                app.installTranslator(t)
                _qt_translators.append(t)
    else:
        QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
