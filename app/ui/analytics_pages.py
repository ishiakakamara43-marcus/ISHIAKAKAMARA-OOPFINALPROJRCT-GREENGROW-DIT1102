"""Finance Management (Image 5) and Reports & Analytics (Image 4) pages."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..models import EXPORTABLE_ENTITIES, Crop, Expense, Harvest, InventoryItem, Task
from ..services.reports import ReportBuilder
from .charts import DonutChart, GroupedBarChart, LineChart
from .dialogs import save_entity
from .export_dialog import export_document, export_records, selected_ids
from ..services.docexport import ExportDoc, Section, make_meta, write_docx, write_pdf
from .icons import PageHeader, make_pixmap
from .pages import table_rows, write_csv
from .widgets import Panel, StatCard, StatusBadge


class _FitBody(QWidget):
    """Page body that never demands more width than the window offers (no horizontal scrolling)."""

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())


# Responsive tiers: vector fonts + spacing only (nothing is scaled, so text/icons/images stay sharp).
# (max viewport width, page margin, spacing, panel margin, KPI value pt, KPI title pt, KPI sub pt,
#  panel title pt, KPI inner margin)
_TIERS = (
    (900, 6, 5, 8, 10.0, 7.0, 6.5, 9.0, 4),
    (1010, 6, 6, 8, 10.5, 7.0, 6.5, 9.0, 5),
    (1130, 8, 7, 10, 11.5, 7.5, 7.0, 9.5, 6),
    (1260, 10, 8, 12, 13.0, 8.0, 7.0, 10.0, 8),
)


class _FitPage(QScrollArea):
    """Scroll area that keeps its content inside the viewport and tightens spacing/fonts on narrow windows."""

    def _init_fit(self, body_layout, rows, panels, cards, extra_buttons=()) -> None:
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._fit_root = body_layout
        self._fit_rows = list(rows)
        self._fit_panels = list(panels)
        self._fit_cards = list(cards)
        self._fit_buttons = list(extra_buttons)
        self._fit_tier = "unset"
        for panel in self._fit_panels:       # long panel titles may shrink instead of widening the page
            panel.title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            panel.header_layout.setStretchFactor(panel.title_lbl, 1)
        for card in self._fit_cards:         # KPI text may shrink instead of widening the page
            for lbl in (card.title_lbl, card.value_lbl, card.sub_lbl):
                lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            card.setMinimumWidth(0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_fit_root"):
            self._apply_fit(self.viewport().width())

    def _apply_fit(self, width: int) -> None:
        tier = next((t for t in _TIERS if width <= t[0]), None)
        if tier == self._fit_tier:
            return
        self._fit_tier = tier
        if tier is None:    # roomy window: original look
            margin, gap, pm, km = 16, 12, 14, 12
            css = ""
            kpi_gap = 10
        else:
            _, margin, gap, pm, val, ttl, sub, ptitle, km = tier
            kpi_gap = max(4, gap - 2)
            css = (
                f"QLabel#statValue {{ font-size: {val}pt; }}"
                f"QLabel#statTitle {{ font-size: {ttl}pt; }}"
                f"QLabel#statSub {{ font-size: {sub}pt; }}"
                f"QLabel#panelTitle {{ font-size: {ptitle}pt; }}"
                "QLabel#badge { padding: 2px 6px; }"
            )
        self.setStyleSheet(css)
        self._fit_root.setContentsMargins(margin, 12, margin, 16)
        self._fit_root.setSpacing(gap)
        for i, lay in enumerate(self._fit_rows):
            lay.setSpacing(kpi_gap if i == 0 else gap)
        for panel in self._fit_panels:
            panel.body.setContentsMargins(pm, 12 if pm > 10 else 8, pm, 12 if pm > 10 else 8)
        for card in self._fit_cards:
            card.layout().setContentsMargins(km, 8, km, 8)


class FinancePage(_FitPage):
    """Finance Management page matching Reference Image 5 with Expense CRUD + Revenue Analytics."""

    changed = pyqtSignal()

    def __init__(self, store, settings_service, current_user, parent=None):
        super().__init__(parent)
        self.store = store
        self.settings = settings_service
        self.current_user = current_user
        self._filter = ""

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        body = _FitBody()
        body.setObjectName("page")
        self.setWidget(body)

        root = QVBoxLayout(body)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(12)

        root.addWidget(
            PageHeader(
                "Finance Management",
                "Track Your Finances, Expenses, and Farm Profitability",
                "Increase Profit,\nBuild Wealth!",
                "finance",
            )
        )

        # ---- 6 KPI Stat Cards ----
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.stats = {
            "inc": StatCard("Total Income", "$0", "", "green", "finance"),
            "exp": StatCard("Total Expenses", "$0", "", "peach", "receipt"),
            "profit": StatCard("Net Profit", "$0", "", "mint", "reports"),
            "avg": StatCard("Avg Expense", "$0", "", "blue", "finance"),
            "tx": StatCard("Transactions", "0", "", "pink", "task"),
            "margin": StatCard("Profit Margin", "0%", "", "lime", "percent"),
        }
        for card in self.stats.values():
            kpi_row.addWidget(card, 1)
        root.addLayout(kpi_row)

        # ---- Middle Row: Financial Overview GroupedBarChart | Expense Breakdown Donut ----
        mid = QHBoxLayout()
        mid.setSpacing(12)

        ov_panel = Panel("Financial Overview (Income · Expenses · Profit)", "reports")
        self.overview_chart = GroupedBarChart()
        ov_panel.body.addWidget(self.overview_chart)
        mid.addWidget(ov_panel, 6)

        exp_panel = Panel("Expense Breakdown", "finance")
        self.exp_donut = DonutChart("Total Expenses")
        exp_panel.body.addWidget(self.exp_donut)
        mid.addWidget(exp_panel, 4)
        root.addLayout(mid)

        # ---- Bottom Row: Expense Transactions CRUD | Income vs Expenses + Summary ----
        bot = QHBoxLayout()
        bot.setSpacing(12)

        tx_panel = Panel("Expense Transactions", "finance")
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search expenses...")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.set_filter)
        add_btn = QPushButton("+ Add Expense")
        add_btn.setObjectName("primary")
        add_btn.setEnabled(current_user.can("create"))
        add_btn.clicked.connect(self.add_expense)
        edit_btn = QPushButton("Edit")
        edit_btn.setEnabled(current_user.can("edit"))
        edit_btn.clicked.connect(self.edit_expense)
        del_btn = QPushButton("Delete")
        del_btn.setObjectName("danger")
        del_btn.setEnabled(current_user.can("delete") and current_user.can("manage_finance"))
        del_btn.clicked.connect(self.delete_expense)
        exp_btn = QPushButton("Export")
        exp_btn.setToolTip("Export to PDF or Word (selected rows or all records)")
        exp_btn.clicked.connect(self.export_csv)

        bar.addWidget(self.search, 2)
        for b in (add_btn, edit_btn, del_btn, exp_btn):
            bar.addWidget(b)
        tx_panel.body.addLayout(bar)

        self.table = QTableWidget()
        headers = Expense.columns()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(210)
        if current_user.can("edit"):
            self.table.doubleClicked.connect(self.edit_expense)
        tx_panel.body.addWidget(self.table)
        bot.addWidget(tx_panel, 6)

        right = QVBoxLayout()
        right.setSpacing(10)
        trend_panel = Panel("Income vs Expenses", "reports")
        self.line_chart = LineChart()
        trend_panel.body.addWidget(self.line_chart)
        right.addWidget(trend_panel)

        self.summary_panel = Panel("Financial Summary", "finance")
        right.addWidget(self.summary_panel)
        bot.addLayout(right, 4)

        root.addLayout(bot)

        # Toolbar: search shrinks, buttons keep their text; table columns share the available width
        self.search.setMinimumWidth(60)
        self.search.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        for b in (add_btn, edit_btn, del_btn, exp_btn):
            b.setMinimumWidth(b.sizeHint().width())
        self.table.setMinimumWidth(0)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.table.horizontalHeader().setMinimumSectionSize(30)
        self.table.horizontalHeader().setStretchLastSection(True)

        self._init_fit(
            root,
            [kpi_row, mid, bot, right],
            [ov_panel, exp_panel, tx_panel, trend_panel, self.summary_panel],
            self.stats.values(),
        )
        self.refresh()

    def set_filter(self, text: str) -> None:
        self._filter = text
        self.refresh()

    def refresh(self) -> None:
        s = self.store
        crops = s.repo(Crop).all()
        harvests = s.repo(Harvest).all()
        all_exp = s.repo(Expense).all()
        tasks = s.repo(Task).all()
        rb = ReportBuilder(crops, harvests, all_exp, tasks)
        money = self.settings.format_money

        rev = rb.total_revenue()
        exp = rb.total_expenses()
        profit = rb.net_profit()
        margin = rb.profit_margin()
        avg_e = exp / max(1, len(all_exp))

        self.stats["inc"].set_values(money(rev), f"{len(harvests)} harvest sales")
        self.stats["exp"].set_values(money(exp), f"{len(all_exp)} expense items")
        self.stats["profit"].set_values(money(profit), "Net earnings")
        self.stats["avg"].set_values(money(avg_e, 2), "Per expense")
        self.stats["tx"].set_values(str(len(all_exp) + len(harvests)), "Total records")
        self.stats["margin"].set_values(f"{margin:.1f}%", "Healthy" if margin >= 25 else "Monitor")

        # Charts
        # Always the real month-by-month figures (one month is simply one group; no invented splits)
        monthly = rb.monthly_finance()
        labels = [m[0] for m in monthly]
        inc_vals = [m[1] for m in monthly]
        exp_vals = [m[2] for m in monthly]
        prof_vals = [m[3] for m in monthly]     # real profit, negative months included

        self.overview_chart.set_data(
            labels,
            [("Income", "#18B24E", inc_vals), ("Expenses", "#2D8CF0", exp_vals), ("Profit", "#F59E0B", prof_vals)],
        )
        self.exp_donut.set_data(
            list(rb.expenses_by_category().items()),
            center_value=money(exp),
            center_label="Expenses",
        )
        self.line_chart.set_series(
            [("Income", "#18B24E", inc_vals), ("Expenses", "#2D8CF0", exp_vals)],
            xlabels=labels,
        )

        # Summary card
        self.summary_panel.clear_content()
        for lbl, val, badge_v in (
            ("Total Revenue", money(rev, 2), "green"),
            ("Total Expenses", money(exp, 2), "amber"),
            ("Net Profit", money(profit, 2), "green" if profit >= 0 else "red"),
            ("Profit Margin", f"{margin:.1f}%", "blue"),
        ):
            r = QHBoxLayout()
            l = QLabel(f"<b>{lbl}</b>")
            l.setStyleSheet("background: transparent;")
            r.addWidget(l, 1)
            r.addWidget(StatusBadge(val, badge_v))
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(r)
            self.summary_panel.body.addWidget(wrap)

        # Table
        items = s.repo(Expense).search(self._filter)
        rows = table_rows(s, Expense, items)
        self.table.setRowCount(len(rows))
        for r, (item, cells) in enumerate(zip(items, rows)):
            for c, text in enumerate(cells):
                cell = QTableWidgetItem(text)
                if c == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item.id)
                self.table.setItem(r, c, cell)
            self.table.setRowHeight(r, 34)

    def _selected(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Select an expense", "Please select a row first.")
            return None
        return self.store.repo(Expense).get(self.table.item(row, 0).data(Qt.ItemDataRole.UserRole))

    def add_expense(self):
        if save_entity(self, self.store, Expense):
            self.changed.emit()

    def edit_expense(self, *_):
        item = self._selected()
        if item and save_entity(self, self.store, Expense, item):
            self.changed.emit()

    def delete_expense(self):
        item = self._selected()
        if not item:
            return
        if QMessageBox.question(self, "Delete expense", f"Delete '{item.summary()}'?") == QMessageBox.StandardButton.Yes:
            self.store.repo(Expense).delete(item.id)
            self.changed.emit()

    def export_csv(self):
        """Export expenses to PDF / Word (or CSV): the highlighted rows, or all of them."""
        items = self.store.repo(Expense).search(self._filter)
        ids = set(selected_ids(self.table))
        chosen = [i for i in items if i.id in ids]
        export_records(
            self, title="Expenses", headers=Expense.columns(),
            all_rows=table_rows(self.store, Expense, items), selected_rows=table_rows(self.store, Expense, chosen),
            default_name="expenses", user=self.current_user, csv_writer=write_csv)


class ReportsPage(_FitPage):
    """Reports & Analytics page matching Reference Image 4."""

    def __init__(self, store, settings_service, parent=None, current_user=None):
        super().__init__(parent)
        self.store = store
        self.settings = settings_service
        self.current_user = current_user

        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)

        body = _FitBody()
        body.setObjectName("page")
        self.setWidget(body)

        root = QVBoxLayout(body)
        root.setContentsMargins(16, 12, 16, 16)
        root.setSpacing(12)

        root.addWidget(
            PageHeader(
                "Reports & Analytics",
                "Track Performance, Analyse Data and Make Better Decisions",
                "Data Driven\nAgriculture!",
                "reports",
            )
        )

        # ---- Top Action Bar ----
        bar = QHBoxLayout()
        note = QLabel("Your data belongs to you: export the report or all farm tables as PDF, Word or open CSV files at any time.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        note.setMinimumWidth(0)
        note.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        save_txt = QPushButton("Export Report")
        save_txt.setToolTip("Save the farm report as PDF, Word or plain text")
        export_all = QPushButton("Export All Data")
        export_all.setToolTip("Every farm table as one PDF / Word document, or as CSV files")
        export_all.setObjectName("primary")
        save_txt.clicked.connect(self.save_report)
        export_all.clicked.connect(self.export_all)
        bar.addWidget(note, 1)
        bar.addWidget(save_txt)
        bar.addWidget(export_all)
        root.addLayout(bar)

        # ---- 6 KPI Stat Cards ----
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.stats = {
            "prod": StatCard("Total Production", "0 kg", "", "mint", "crop"),
            "rev": StatCard("Total Revenue", "$0", "", "ocean", "finance"),
            "exp": StatCard("Total Expenses", "$0", "", "peach", "receipt"),
            "profit": StatCard("Net Profit", "$0", "", "lime", "trend"),
            "margin": StatCard("Profit Margin", "0%", "", "purple", "percent"),
            "rate": StatCard("Task Success", "0%", "", "pink", "task"),
        }
        for card in self.stats.values():
            kpi_row.addWidget(card, 1)
        root.addLayout(kpi_row)

        # ---- Middle Row: Crop Performance GroupedBar | Key Insights ----
        mid = QHBoxLayout()
        mid.setSpacing(12)

        perf_panel = Panel("Crop Performance (Yield kg vs Revenue)", "reports")
        self.crop_perf = GroupedBarChart()
        perf_panel.body.addWidget(self.crop_perf)
        mid.addWidget(perf_panel, 6)

        self.insights_panel = Panel("Key Insights", "leaf")
        mid.addWidget(self.insights_panel, 4)
        root.addLayout(mid)

        # ---- Bottom Row: Production by Crop Donut | Text Report Preview ----
        bot = QHBoxLayout()
        bot.setSpacing(12)

        d_panel = Panel("Production by Crop", "crop")
        self.prod_donut = DonutChart("Total kg")
        d_panel.body.addWidget(self.prod_donut)
        bot.addWidget(d_panel, 4)

        txt_panel = Panel("Detailed Farm Report", "task")
        detail_btn = QPushButton("Export")
        detail_btn.setObjectName("primary")
        detail_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        detail_btn.setToolTip("Export the Detailed Farm Report as PDF, Word or Excel, using your actual farm records")
        detail_btn.clicked.connect(self.export_detailed_report)
        txt_panel.header_layout.addWidget(detail_btn)
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        self.text.setMinimumHeight(210)
        txt_panel.body.addWidget(self.text)
        bot.addWidget(txt_panel, 6)

        root.addLayout(bot)

        self.text.setMinimumWidth(0)
        self.text.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.text.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        for b in (save_txt, export_all, detail_btn):
            b.setMinimumWidth(b.sizeHint().width())

        self._init_fit(
            root,
            [kpi_row, mid, bot, bar],
            [perf_panel, self.insights_panel, d_panel, txt_panel],
            self.stats.values(),
        )
        self.refresh()

    def builder(self) -> ReportBuilder:
        s = self.store
        return ReportBuilder(
            s.repo(Crop).all(),
            s.repo(Harvest).all(),
            s.repo(Expense).all(),
            s.repo(Task).all(),
            s.repo(InventoryItem).all(),
        )

    def refresh(self) -> None:
        rb = self.builder()
        money = self.settings.format_money
        prod_kg = rb.total_production_kg()
        tc = rb.task_counts()
        total_t = sum(tc.values())
        done_rate = round(tc.get("Done", 0) / max(1, total_t) * 100)

        self.stats["prod"].set_values(f"{prod_kg / 1000:.2f} t", f"{prod_kg:,.0f} kg total")
        self.stats["rev"].set_values(money(rb.total_revenue()), "Gross sales")
        self.stats["exp"].set_values(money(rb.total_expenses()), "Total costs")
        self.stats["profit"].set_values(money(rb.net_profit()), "Net income")
        self.stats["margin"].set_values(f"{rb.profit_margin():.1f}%", "Return rate")
        self.stats["rate"].set_values(f"{done_rate}%", f"{tc.get('Done', 0)}/{total_t} tasks done")

        # Crop performance chart
        y_map = rb.yield_by_crop()
        r_map = rb.revenue_by_crop()
        expected: dict[str, float] = {}
        for c in self.store.repo(Crop).all():
            expected[c.name] = expected.get(c.name, 0.0) + c.expected_yield_kg
        crops_top = list(y_map.keys())[:5]
        self.crop_perf.set_data(
            crops_top,
            [
                ("Yield (×100 kg)", "#18B24E", [round(y_map[k] / 100.0, 1) for k in crops_top]),
                ("Revenue (×$100)", "#F59E0B", [round(r_map.get(k, 0.0) / 100.0, 1) for k in crops_top]),
            ],
            line_overlay=("Expected yield (×100 kg)", "#2D8CF0", [round(expected.get(k, 0.0) / 100.0, 1) for k in crops_top]),
        )

        # Donut
        self.prod_donut.set_data(
            list(y_map.items()),
            center_value=f"{prod_kg / 1000:.1f}T",
            center_label="Total",
        )

        # Insights
        self.insights_panel.clear_content()
        for ic_name, text in rb.key_insights():
            r = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(make_pixmap(ic_name, 18, "#169B46"))
            ic.setStyleSheet("background: transparent;")
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            lbl.setStyleSheet("background: transparent; font-size: 8.5pt;")
            r.addWidget(ic, 0, Qt.AlignmentFlag.AlignTop)
            r.addWidget(lbl, 1)
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(r)
            self.insights_panel.body.addWidget(wrap)
        self.insights_panel.body.addStretch()

        self.text.setPlainText(rb.as_text())

    def _meta(self, scope: str = "") -> list:
        farm = ""
        try:
            farm = self.settings.get("farm_name") or ""
        except Exception:
            pass
        return make_meta(self.current_user, None, scope, farm)

    def save_report(self) -> None:
        """Export the farm report as PDF, Word or plain text."""
        def write_txt(path: str) -> None:
            Path(path).write_text(self.builder().as_text(), encoding="utf-8")
        export_document(self, title="Farm Report", default_name="greengrow_report",
                        build_doc=lambda _cards: self.builder().as_document(self._meta("Full farm report")),
                        other_writers={"txt": write_txt})

    def _detailed_document(self) -> ExportDoc:
        """The Detailed Farm Report built from the live database records (summary + every underlying record)."""
        s = self.store
        tables = []
        for cls, heading in ((Crop, "Crop records"), (Harvest, "Harvest records"), (Expense, "Expense records"),
                             (Task, "Task records"), (InventoryItem, "Inventory records")):
            tables.append((heading, cls.columns(), table_rows(s, cls, s.repo(cls).all())))
        return self.builder().as_detailed_document(self._meta("Detailed farm report"), tables,
                                                   currency=self.settings.currency_symbol())

    def export_detailed_report(self) -> None:
        """Export the Detailed Farm Report as a formatted PDF, Word (DOCX) or Excel (XLSX) file."""
        export_document(self, title="Detailed Farm Report", default_name="greengrow_detailed_report",
                        formats=("pdf", "docx", "xlsx"), build_doc=lambda _cards: self._detailed_document())

    def export_all(self) -> None:
        """Every farm table: one PDF / Word document, or one CSV file per table in a folder."""
        def build(_cards: bool) -> ExportDoc:
            secs = []
            for cls in EXPORTABLE_ENTITIES:
                items = self.store.repo(cls).all()
                secs.append(Section(cls.TITLE or cls.TABLE, "table", cls.columns(),
                                    table_rows(self.store, cls, items)))
            return ExportDoc("GreenGrow - All Farm Data", f"{len(secs)} tables, all records",
                             self._meta("All records"), secs, landscape=True)

        from .export_dialog import ExportDialog
        dlg = ExportDialog(self, "All Data", 0, 0, ("pdf", "docx", "csv"), offer_scope=False, offer_layout=False)
        if dlg.exec() != ExportDialog.DialogCode.Accepted:
            return
        fmt = dlg.fmt()
        try:
            if fmt == "csv":
                folder = QFileDialog.getExistingDirectory(self, "Choose a folder for the CSV files")
                if not folder:
                    return
                for cls in EXPORTABLE_ENTITIES:
                    items = self.store.repo(cls).all()
                    write_csv(Path(folder) / f"{cls.TABLE}.csv", cls.columns(), table_rows(self.store, cls, items))
                QMessageBox.information(self, "Export complete", f"{len(EXPORTABLE_ENTITIES)} CSV files saved to\n{folder}")
                return
            ext = ".pdf" if fmt == "pdf" else ".docx"
            filt = "PDF document (*.pdf)" if fmt == "pdf" else "Word document (*.docx)"
            path, _ = QFileDialog.getSaveFileName(self, "Export All Data", f"greengrow_all_data{ext}", filt)
            if not path:
                return
            if not path.lower().endswith(ext):
                path += ext
            (write_pdf if fmt == "pdf" else write_docx)(build(False), path)
            QMessageBox.information(self, "Export complete", f"All farm data saved to\n{path}")
        except Exception as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
