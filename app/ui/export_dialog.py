"""The one Export window used by every Export button in GreenGrow.

Pick a format (PDF or Word; CSV stays available where the page had it), choose whether to export the
selected records or all records, then choose where to save. The document includes every column
(or one full "Field / Value" card per record), so it is complete and ready to print.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QMessageBox,
    QRadioButton,
    QVBoxLayout,
)

from ..services.docexport import ExportDoc, Section, make_meta, write_docx, write_pdf, write_xlsx

_EXT = {"pdf": ("PDF document (*.pdf)", ".pdf"), "docx": ("Word document (*.docx)", ".docx"),
        "xlsx": ("Excel workbook (*.xlsx)", ".xlsx"), "csv": ("CSV files (*.csv)", ".csv"), "txt": ("Text files (*.txt)", ".txt")}
_LABEL = {"pdf": "PDF (print-ready)", "docx": "Word (DOCX)", "xlsx": "Excel (XLSX)", "csv": "CSV (spreadsheet)", "txt": "Plain text (.txt)"}


def selected_ids(table, col: int = 0) -> list:
    """Record ids (stored on column `col`) of every highlighted row, top to bottom."""
    from PyQt6.QtCore import Qt as _Qt
    rows = sorted({i.row() for i in table.selectionModel().selectedRows()} |
                  {i.row() for i in table.selectedIndexes()})
    out = []
    for r in rows:
        item = table.item(r, col)
        if item is not None and item.data(_Qt.ItemDataRole.UserRole) is not None:
            out.append(item.data(_Qt.ItemDataRole.UserRole))
    return out


class ExportDialog(QDialog):
    def __init__(self, parent, title: str, n_selected: int, n_all: int, formats: tuple[str, ...],
                 offer_scope: bool = True, offer_layout: bool = True):
        super().__init__(parent)
        self.setWindowTitle(f"Export {title}")
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 14)
        lay.setSpacing(10)
        lay.addWidget(QLabel(f"<b style='font-size:12pt;color:#14532D;'>Export {title}</b><br>"
                             "<span style='color:#647569;'>Choose a format and which records to include.</span>"))

        self.fmt_group = QButtonGroup(self)
        self.fmt_buttons: dict[str, QRadioButton] = {}
        lay.addWidget(QLabel("<b>Format</b>"))
        for i, f in enumerate(formats):
            rb = QRadioButton(_LABEL[f])
            rb.setChecked(i == 0)
            self.fmt_group.addButton(rb)
            self.fmt_buttons[f] = rb
            lay.addWidget(rb)

        self.scope_selected = QRadioButton(f"Selected records ({n_selected})")
        self.scope_all = QRadioButton(f"All records ({n_all})")
        if offer_scope:
            lay.addWidget(QLabel("<b>Records</b>"))
            grp = QButtonGroup(self)
            grp.addButton(self.scope_selected)
            grp.addButton(self.scope_all)
            self.scope_selected.setEnabled(n_selected > 0)
            if n_selected > 0:
                self.scope_selected.setChecked(True)
            else:
                self.scope_all.setChecked(True)
                self.scope_selected.setToolTip("Highlight one or more rows in the table first")
            lay.addWidget(self.scope_selected)
            lay.addWidget(self.scope_all)
        else:
            self.scope_all.setChecked(True)

        self.layout_table = QRadioButton("Table (one row per record)")
        self.layout_cards = QRadioButton("Full details (one card per record)")
        self.layout_table.setChecked(True)
        if offer_layout:
            lay.addWidget(QLabel("<b>Layout</b>  <span style='color:#647569;'>(PDF / Word)</span>"))
            g2 = QButtonGroup(self)
            g2.addButton(self.layout_table)
            g2.addButton(self.layout_cards)
            lay.addWidget(self.layout_table)
            lay.addWidget(self.layout_cards)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText("Export")
        ok.setObjectName("primary")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def fmt(self) -> str:
        return next(f for f, rb in self.fmt_buttons.items() if rb.isChecked())

    def use_selected(self) -> bool:
        return self.scope_selected.isEnabled() and self.scope_selected.isChecked()

    def use_cards(self) -> bool:
        return self.layout_cards.isChecked()


def _ask_path(parent, title: str, default_name: str, fmt: str) -> str:
    filt, ext = _EXT[fmt]
    path, _ = QFileDialog.getSaveFileName(parent, f"Export {title}", f"{default_name}{ext}", filt)
    if path and not path.lower().endswith(ext):
        path += ext
    return path


def _farm(parent) -> str:
    win = parent.window() if parent is not None else None
    settings = getattr(win, "settings", None)
    try:
        return (settings.get("farm_name") or "") if settings is not None else ""
    except Exception:
        return ""


def export_records(parent, *, title: str, headers: list[str], all_rows: list[list[str]],
                   selected_rows: list[list[str]] | None = None, default_name: str, user=None,
                   csv_writer=None, subtitle: str = "", record_title_col: int = 1,
                   offer_scope: bool = True) -> bool:
    """Ask what to export, then save it. Returns True when a file was written.

    headers / rows hold the display text of every column. `csv_writer(path, headers, rows)` keeps the
    page's original CSV export (pass None to offer PDF and Word only).
    """
    selected_rows = selected_rows or []
    formats = ("pdf", "docx") + (("csv",) if csv_writer is not None else ())
    dlg = ExportDialog(parent, title, len(selected_rows), len(all_rows), formats, offer_scope=offer_scope)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    fmt = dlg.fmt()
    rows = selected_rows if (offer_scope and dlg.use_selected()) else all_rows
    if not rows:
        QMessageBox.information(parent, "Export", "There are no records to export.")
        return False
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    path = _ask_path(parent, title, f"{default_name}_{stamp}", fmt)
    if not path:
        return False
    scope = "Selected records" if (offer_scope and dlg.use_selected()) else "All records"
    try:
        if fmt == "csv":
            csv_writer(path, headers, rows)
        else:
            kind = "records" if dlg.use_cards() else "table"
            sec = Section(heading=title, kind=kind, headers=list(headers), rows=[list(r) for r in rows],
                          record_title_col=min(record_title_col, max(0, len(headers) - 1)))
            doc = ExportDoc(title=f"{title} Report", subtitle=f"{scope} - {len(rows)} record(s)",
                            meta=make_meta(user, len(rows), scope, _farm(parent)), sections=[sec])
            (write_pdf if fmt == "pdf" else write_docx)(doc, path)
    except Exception as exc:
        QMessageBox.critical(parent, "Export failed", str(exc))
        return False
    QMessageBox.information(parent, "Exported", f"Saved {len(rows)} record(s) to\n{path}")
    return True


def export_document(parent, *, title: str, build_doc, default_name: str, formats: tuple[str, ...] = ("pdf", "docx"),
                    other_writers: dict | None = None) -> bool:
    """Export a ready-made document (reports, bundles). `build_doc(layout_cards: bool) -> ExportDoc`.

    `other_writers` maps extra formats ("txt", "csv") to callables(path) so the old buttons lose nothing.
    """
    other_writers = other_writers or {}
    formats = tuple(formats) + tuple(f for f in other_writers if f not in formats)
    dlg = ExportDialog(parent, title, 0, 0, formats, offer_scope=False, offer_layout=False)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return False
    fmt = dlg.fmt()
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    path = _ask_path(parent, title, f"{default_name}_{stamp}", fmt)
    if not path:
        return False
    try:
        if fmt in other_writers:
            other_writers[fmt](path)
        else:
            {"pdf": write_pdf, "xlsx": write_xlsx}.get(fmt, write_docx)(build_doc(False), path)
    except Exception as exc:
        QMessageBox.critical(parent, "Export failed", str(exc))
        return False
    QMessageBox.information(parent, "Exported", f"Saved to\n{path}")
    return True


__all__ = ["ExportDialog", "export_records", "export_document", "selected_ids", "Path", "Qt"]
