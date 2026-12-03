"""Inventory Management page matching GreenGrow Reference Image 8."""
from __future__ import annotations

import csv
from collections import defaultdict

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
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

from ..models import Entity, InventoryItem
from .charts import DonutChart
from .dialogs import save_entity
from .export_dialog import export_records, selected_ids
from .pages import write_csv
from .icons import PageHeader, make_icon, make_pixmap
from .widgets import Panel, StatCard, StatusBadge


class InventoryPage(QScrollArea):
    changed = pyqtSignal()

    def __init__(self, store, settings_service, current_user, parent=None):
        super().__init__(parent)
        self.store = store
        self.settings = settings_service
        self.current_user = current_user
        self._category = "All"
        self._status_filter = "All Status"
        self._search = ""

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
                "Inventory Management",
                "Track and Manage Your Farm Supplies",
                "Be Ready,\nFarm Productively!",
                "inventory",
            )
        )

        # ---- 6 KPI Stat Cards ----
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.stats = {
            "total": StatCard("Total Items", "0", "", "green", "inventory"),
            "value": StatCard("Total Value", "$0", "", "peach", "finance"),
            "instock": StatCard("In Stock", "0", "", "mint", "check"),
            "low": StatCard("Low Stock", "0", "", "pink", "alert"),
            "reserved": StatCard("Reserved", "0", "", "blue", "clock"),
            "expired": StatCard("Expired", "0", "", "lime", "calendar"),
        }
        for card in self.stats.values():
            kpi_row.addWidget(card, 1)
        root.addLayout(kpi_row)

        # ---- Category Filter Chips + Add Item ----
        cat_bar = QHBoxLayout()
        cat_bar.setSpacing(6)
        cat_lbl = QLabel("<b>Categories:</b>")
        cat_lbl.setStyleSheet("background: transparent;")
        cat_bar.addWidget(cat_lbl)
        self._cat_buttons: dict[str, QPushButton] = {}
        for cat in ("All",) + InventoryItem.CATEGORIES[:6]:
            btn = QPushButton(cat)
            btn.setObjectName("chip")
            btn.setProperty("active", cat == "All")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, c=cat: self._select_category(c))
            self._cat_buttons[cat] = btn
            cat_bar.addWidget(btn)
        cat_bar.addStretch()

        self.add_btn = QPushButton("  + Add Item")
        self.add_btn.setObjectName("primary")
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.setEnabled(self.current_user.can("create"))
        self.add_btn.clicked.connect(self.add_item)
        cat_bar.addWidget(self.add_btn)
        root.addLayout(cat_bar)

        # ---- Main Inventory Table Panel ----
        tbl_panel = Panel("Inventory Items", "inventory")
        ctrl = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search items...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(self.set_filter)
        self.status_combo = QComboBox()
        self.status_combo.addItems(("All Status",) + InventoryItem.STATUSES)
        self.status_combo.currentTextChanged.connect(self._set_status_filter)

        self.edit_btn = QPushButton("Edit")
        self.edit_btn.setEnabled(self.current_user.can("edit"))
        self.edit_btn.clicked.connect(self.edit_item)
        self.del_btn = QPushButton("Delete")
        self.del_btn.setObjectName("danger")
        self.del_btn.setEnabled(self.current_user.can("delete"))
        self.del_btn.clicked.connect(self.delete_item)
        export_btn = QPushButton("Export")
        export_btn.setToolTip("Export to PDF or Word (selected rows or all items)")
        export_btn.clicked.connect(self.export_csv)

        ctrl.addWidget(self.search_edit, 2)
        ctrl.addWidget(self.status_combo)
        ctrl.addWidget(self.edit_btn)
        ctrl.addWidget(self.del_btn)
        ctrl.addWidget(export_btn)
        tbl_panel.body.addLayout(ctrl)

        self.table = QTableWidget()
        headers = ["#"] + InventoryItem.columns()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setMinimumHeight(250)
        if self.current_user.can("edit"):
            self.table.doubleClicked.connect(self.edit_item)
        tbl_panel.body.addWidget(self.table)

        self.count_lbl = QLabel()
        self.count_lbl.setObjectName("muted")
        tbl_panel.body.addWidget(self.count_lbl)
        root.addWidget(tbl_panel)

        # ---- Bottom Analytics Row: Stock Status Donut | Low Stock Alerts | Category Valuation ----
        bot = QHBoxLayout()
        bot.setSpacing(12)

        donut_panel = Panel("Stock Status", "reports")
        self.donut = DonutChart("In Stock")
        donut_panel.body.addWidget(self.donut)
        bot.addWidget(donut_panel, 3)

        self.alerts_panel = Panel("Low Stock Alerts", "alert")
        bot.addWidget(self.alerts_panel, 4)

        self.summary_panel = Panel("Value by Category", "finance")
        bot.addWidget(self.summary_panel, 4)

        root.addLayout(bot)
        self.refresh()

    def _select_category(self, category: str) -> None:
        self._category = category
        for cat, btn in self._cat_buttons.items():
            btn.setProperty("active", cat == category)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.refresh()

    def _set_status_filter(self, status: str) -> None:
        self._status_filter = status
        self.refresh()

    def set_filter(self, text: str) -> None:
        self._search = text
        self.refresh()

    def _filtered_items(self) -> list[InventoryItem]:
        items = self.store.repo(InventoryItem).search(self._search)
        if self._category != "All":
            items = [i for i in items if i.category == self._category]
        if self._status_filter != "All Status":
            items = [i for i in items if i.status == self._status_filter]
        return items

    def refresh(self) -> None:
        all_items: list[InventoryItem] = self.store.repo(InventoryItem).all()
        money = self.settings.format_money

        total_val = sum(i.total_value for i in all_items)
        in_stock = sum(1 for i in all_items if i.status == "In Stock")
        low_stock = sum(1 for i in all_items if i.is_low_stock())
        reserved = sum(1 for i in all_items if i.status == "Reserved")
        expired = sum(1 for i in all_items if i.is_expired())
        in_pct = round(in_stock / len(all_items) * 100) if all_items else 0

        self.stats["total"].set_values(str(len(all_items)), "Tracked supplies")
        self.stats["value"].set_values(money(total_val), "Total stock value")
        self.stats["instock"].set_values(str(in_stock), f"↑ {in_pct}% of items")
        self.stats["low"].set_values(str(low_stock), "Needs reorder" if low_stock else "Healthy levels")
        self.stats["reserved"].set_values(str(reserved), "Allocated stock")
        self.stats["expired"].set_values(str(expired), "Check shelf life")

        # Table population
        items = self._filtered_items()
        self.table.setRowCount(len(items))
        fields = InventoryItem.visible_fields()
        for r, item in enumerate(items):
            num = QTableWidgetItem(str(r + 1))
            num.setData(Qt.ItemDataRole.UserRole, item.id)
            num.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(r, 0, num)

            cells = [Entity.format_value(s, getattr(item, s.name)) for s in fields] + item.extra_values()
            for c, val in enumerate(cells, start=1):
                spec_name = fields[c - 1].name if c - 1 < len(fields) else "extra"
                if spec_name == "status":
                    wrap = QWidget()
                    wrap.setStyleSheet("background: transparent;")
                    wl = QHBoxLayout(wrap)
                    wl.setContentsMargins(4, 2, 4, 2)
                    wl.addWidget(StatusBadge(val))
                    self.table.setCellWidget(r, c, wrap)
                else:
                    cell = QTableWidgetItem(val if val else "—")
                    self.table.setItem(r, c, cell)
            self.table.setRowHeight(r, 36)
        self.count_lbl.setText(f"Showing {len(items)} of {len(all_items)} inventory item(s)")

        # Donut chart
        counts = defaultdict(int)
        for i in all_items:
            counts[i.status] += 1
        self.donut.set_data(list(counts.items()), center_value=f"{in_pct}%", center_label="In Stock")

        # Low stock alerts
        self.alerts_panel.clear_content()
        alerts = [i for i in all_items if i.is_low_stock() or i.is_expired()][:5]
        for item in alerts:
            row = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(make_pixmap("alert", 18, "#DC2626"))
            ic.setStyleSheet("background: transparent;")
            name = QLabel(f"<b>{item.name}</b><br><span style='color:#647569;font-size:8pt;'>{item.category}</span>")
            name.setStyleSheet("background: transparent;")
            pill = StatusBadge(f"Only {item.quantity:g} {item.unit}", "red")
            hint = QLabel("Reorder soon")
            hint.setObjectName("muted")
            row.addWidget(ic)
            row.addWidget(name, 1)
            row.addWidget(pill)
            row.addWidget(hint)
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(row)
            self.alerts_panel.body.addWidget(wrap)
        if not alerts:
            self.alerts_panel.body.addWidget(QLabel("All stock levels are healthy."))
        self.alerts_panel.body.addStretch()

        # Value by category summary
        self.summary_panel.clear_content()
        by_cat: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))
        for i in all_items:
            cnt, val = by_cat[i.category]
            by_cat[i.category] = (cnt + 1, val + i.total_value)
        for cat, (cnt, val) in sorted(by_cat.items(), key=lambda kv: kv[1][1], reverse=True)[:5]:
            row = QHBoxLayout()
            lbl = QLabel(f"<b>{cat}</b>")
            lbl.setStyleSheet("background: transparent;")
            pill = StatusBadge(f"{cnt} item(s)", "green")
            amt = QLabel(f"<b>{money(val, 2)}</b>")
            amt.setStyleSheet("background: transparent; color: #14532D;")
            row.addWidget(lbl, 1)
            row.addWidget(pill)
            row.addWidget(amt)
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(row)
            self.summary_panel.body.addWidget(wrap)
        if not by_cat:
            self.summary_panel.body.addWidget(QLabel("No inventory recorded yet."))
        self.summary_panel.body.addStretch()

    def _selected(self) -> InventoryItem | None:
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select an item", "Please select an inventory row first.")
            return None
        return self.store.repo(InventoryItem).get(self.table.item(row, 0).data(Qt.ItemDataRole.UserRole))

    def add_item(self) -> None:
        if save_entity(self, self.store, InventoryItem):
            self.changed.emit()

    def edit_item(self, *_) -> None:
        item = self._selected()
        if item and save_entity(self, self.store, InventoryItem, item):
            self.changed.emit()

    def delete_item(self) -> None:
        item = self._selected()
        if not item:
            return
        ask = QMessageBox.question(self, "Delete item", f"Delete '{item.summary()}'?\nThis cannot be undone.")
        if ask == QMessageBox.StandardButton.Yes:
            try:
                self.store.repo(InventoryItem).delete(item.id)
                self.changed.emit()
            except Exception as exc:
                QMessageBox.critical(self, "Database error", str(exc))

    def export_csv(self) -> None:
        """Export inventory to PDF / Word (or CSV): the highlighted rows, or every listed item."""
        items = self._filtered_items()
        ids = set(selected_ids(self.table))
        fields = InventoryItem.visible_fields()

        def rows_of(objs):
            return [[Entity.format_value(s, getattr(it, s.name)) for s in fields] + it.extra_values() for it in objs]

        export_records(
            self, title="Inventory", headers=InventoryItem.columns(), all_rows=rows_of(items),
            selected_rows=rows_of([i for i in items if i.id in ids]), default_name="inventory_items",
            user=self.current_user, csv_writer=write_csv, record_title_col=0)
