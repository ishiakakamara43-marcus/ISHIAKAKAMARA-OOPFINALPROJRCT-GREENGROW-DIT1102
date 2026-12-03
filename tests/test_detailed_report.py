"""Detailed Farm Report export: real sample records -> formatted PDF / Word / Excel content (no screen needed).

The records come from database/sample_data.sql (loaded into an in-memory SQLite copy), pass through the real
Store / repositories, and are turned into documents by the same code the "Export" button on the
Reports & Analytics page uses.
"""
import os
import re
import sqlite3
import sys
import tempfile
import types
import unittest
import zipfile
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from xml.dom import minidom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.data.repository import Store  # noqa: E402
from app.models import Crop, Expense, Harvest, InventoryItem, Task  # noqa: E402
from app.services.docexport import write_docx, write_xlsx  # noqa: E402
from app.services.reports import ReportBuilder  # noqa: E402
from app.services.settings import SettingsService  # noqa: E402


class SqliteDB:
    """Just enough of Database for Store.load_all(): SELECT * FROM <table> ORDER BY id (dates become date objects)."""

    def __init__(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row

    def execute(self, sql, params=None):
        sql = " ".join(sql.split())
        m = re.match(r"SELECT \* FROM (\w+)", sql)
        if not m:
            return []                                    # signatures, settings: not needed here
        rows = []
        try:
            fetched = self.conn.execute(f"SELECT * FROM {m.group(1)} ORDER BY id").fetchall()
        except sqlite3.OperationalError:
            return []                                    # a table the sample data does not fill (e.g. climate readings)
        for r in fetched:
            row = {}
            for k in r.keys():
                v = r[k]
                if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                    v = date.fromisoformat(v)
                elif isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?", v):
                    v = datetime.fromisoformat(v)
                row[k] = v
            rows.append(row)
        return rows


def load_sample_data(db: SqliteDB) -> None:
    text = (ROOT / "database" / "sample_data.sql").read_text(encoding="utf-8")
    for table, cols, body in re.findall(r"INSERT INTO (\w+) \(([^)]*)\)\s*VALUES(.*?);\s*(?:\n|$)", text, re.S):
        names = [c.strip() for c in cols.split(",")]
        db.conn.execute(f"CREATE TABLE IF NOT EXISTS {table} (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                        + ", ".join(names) + ")")
        body = re.sub(r"\s*ON CONFLICT\s*\([^)]*\)\s*DO NOTHING\s*$", "", body.strip())
        body = re.sub(r"CURRENT_DATE\s*([+-])\s*(\d+)", lambda m: f"date('now','{m.group(1)}{m.group(2)} day')", body)
        body = body.replace("CURRENT_DATE", "date('now')").replace("TRUE", "1").replace("FALSE", "0")
        db.conn.execute(f"INSERT INTO {table} ({', '.join(names)}) VALUES {body}")
    db.conn.commit()


def import_reports_page():
    """app.ui.analytics_pages needs PyQt6 at import time; where it is not installed, use throw-away stand-ins."""
    try:
        import PyQt6  # noqa: F401
        from app.ui import analytics_pages
        return analytics_pages
    except ImportError:
        pass

    class _Meta(type):
        def __getattr__(cls, name):
            if name.startswith("__"):
                raise AttributeError(name)
            return _make(name)

    def _make(name):
        return _Meta(name, (), {"__init__": lambda self, *a, **k: None,
                                "__call__": lambda self, *a, **k: (a[0] if a and callable(a[0]) else self)})

    class _Stub(types.ModuleType):
        def __getattr__(self, name):
            if name.startswith("__"):
                raise AttributeError(name)
            return _make(name)

    before = set(sys.modules)
    for name in ("PyQt6", "PyQt6.QtCore", "PyQt6.QtGui", "PyQt6.QtWidgets", "PyQt6.QtPdf", "PyQt6.QtSvg"):
        sys.modules[name] = _Stub(name)
    try:
        from app.ui import analytics_pages
        return analytics_pages
    finally:
        for name in [n for n in sys.modules if n.startswith("PyQt6")]:
            del sys.modules[name]                       # never leave fake Qt behind for the other tests
        for name in set(sys.modules) - before:
            if name.startswith("app.ui") and name != "app.ui.analytics_pages" and not name.startswith("app.ui.analytics"):
                pass


class DetailedReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = SqliteDB()
        load_sample_data(cls.db)
        cls.store = Store(cls.db)
        cls.store.load_all()
        cls.pages = import_reports_page()
        cls.settings = SettingsService(cls.store)
        cls.user = SimpleNamespace(full_name="Ishiaka Kamara", username="admin", user_role="Admin")

    def page(self):
        """The bits of ReportsPage that the export uses, without drawing any window."""
        RP = self.pages.ReportsPage
        page = SimpleNamespace(store=self.store, settings=self.settings, current_user=self.user)
        page.builder = lambda: RP.builder(page)
        page._meta = lambda scope="": RP._meta(page, scope)
        page._detailed_document = lambda: RP._detailed_document(page)
        return page

    def doc(self):
        return self.page()._detailed_document()

    # ---- content comes from the real records
    def test_sample_records_loaded(self):
        self.assertEqual(len(self.store.repo(Crop).all()), 6)
        self.assertEqual(len(self.store.repo(Harvest).all()), 6)

    def test_summary_matches_database_totals(self):
        rb = ReportBuilder(*[self.store.repo(c).all() for c in (Crop, Harvest, Expense, Task, InventoryItem)][:5])
        doc = self.doc()
        facts = {r[0]: r[1] for s in doc.sections if s.heading == "Financial summary" for r in s.rows}
        self.assertEqual(facts["Total revenue ($)"], f"{rb.total_revenue():,.2f}")
        self.assertEqual(facts["Total expenses ($)"], f"{rb.total_expenses():,.2f}")
        self.assertEqual(facts["Net profit ($)"], f"{rb.net_profit():,.2f}")
        self.assertAlmostEqual(rb.total_revenue(), 2350 * 1.35 + 1450 * 1.15 + 1820 * 0.95 + 980 * 1.65 + 650 * 0.9 + 420 * 1.1, 2)

    def test_every_database_record_is_included(self):
        doc = self.doc()
        tables = {s.heading: s for s in doc.sections}
        self.assertEqual(len(tables["Harvest records"].rows), 6)
        self.assertEqual(len(tables["Expense records"].rows), 6)
        self.assertEqual(len(tables["Crop records"].rows), 6)
        self.assertEqual(len(tables["Task records"].rows), 6)
        self.assertEqual(len(tables["Inventory records"].rows), len(self.store.repo(InventoryItem).all()))
        flat = " | ".join(" ".join(r) for s in doc.sections for r in s.rows)
        for needle in ("Tomato & Onion Seed Packs", "Roma VF", "NPK Fertilizer 15-15-15", "Aminata Sesay"):
            self.assertIn(needle, flat)
        self.assertEqual(tables["Harvest records"].headers[-1], "Revenue")

    def test_report_has_professional_header_and_sections(self):
        doc = self.doc()
        self.assertEqual(doc.title, "GreenGrow Detailed Farm Report")
        meta = dict(doc.meta)
        self.assertEqual(meta["Farm"], "GreenGrow Farm")
        self.assertIn("Ishiaka Kamara", meta["Exported by"])
        headings = [s.heading for s in doc.sections]
        for h in ("Report overview", "Financial summary", "Yield and revenue by crop", "Expenses by category",
                  "Task status", "Inventory summary", "Key insights", "Harvest records"):
            self.assertIn(h, headings)

    # ---- the files
    def test_docx_is_valid_and_complete(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "r.docx")
            write_docx(self.doc(), path)
            with zipfile.ZipFile(path) as zf:
                self.assertIsNone(zf.testzip())
                for n in zf.namelist():
                    minidom.parseString(zf.read(n))
                xml = zf.read("word/document.xml").decode("utf-8")
        for needle in ("Detailed Farm Report", "Harvest records", "Tomato &amp; Onion Seed Packs", "Total revenue ($)"):
            self.assertIn(needle, xml)

    def test_xlsx_has_a_sheet_per_table_with_numeric_cells(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "r.xlsx")
            write_xlsx(self.doc(), path)
            with zipfile.ZipFile(path) as zf:
                self.assertIsNone(zf.testzip())
                for n in zf.namelist():
                    minidom.parseString(zf.read(n))
            try:
                import openpyxl
            except ImportError:
                self.skipTest("openpyxl not installed (only used to read the file back)")
            wb = openpyxl.load_workbook(path)
            self.assertEqual(wb.sheetnames[0], "Summary")
            for name in ("Harvest records", "Expense records", "Crop records", "Task records", "Inventory records"):
                self.assertIn(name, wb.sheetnames)
            ws = wb["Harvest records"]
            self.assertEqual(ws.max_row, 7)                                   # header + 6 harvests
            self.assertIsInstance(ws.cell(2, 3).value, (int, float))          # quantity is a real number
            self.assertIsInstance(ws.cell(2, ws.max_column).value, (int, float))   # revenue is a real number
            self.assertEqual(ws.cell(2, ws.max_column).number_format, "#,##0.00")  # shown as 3,172.50
            self.assertEqual(ws.freeze_panes, "A2")
            share = wb["Yield and revenue by crop"].cell(2, 4)
            self.assertEqual(share.number_format, "0.0%")                          # shown as 34.4%
            self.assertAlmostEqual(share.value, 0.344, 3)

    def test_other_exports_keep_their_plain_excel_look(self):
        """The number formats are opt-in: a document that does not ask for them is written exactly as before."""
        from app.services.docexport import ExportDoc, Section
        doc = ExportDoc("T", "", [], [Section("Data", "table", ["A"], [["1,234.50"], ["57.9%"]])])
        self.assertFalse(doc.polished_xlsx)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.xlsx")
            write_xlsx(doc, path)
            with zipfile.ZipFile(path) as zf:
                sheet = zf.read("xl/worksheets/sheet2.xml").decode("utf-8")
        self.assertNotIn("pageSetup", sheet)
        self.assertIn('<c r="A2" s="0"><v>1234.50</v></c>', sheet)
        self.assertIn('<c r="A3" s="4">', sheet)

    def test_pdf_when_qt_available(self):
        try:
            from PyQt6.QtWidgets import QApplication
            from app.services.docexport import write_pdf
        except Exception:
            self.skipTest("PyQt6 not installed")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "r.pdf")
            write_pdf(self.doc(), path)
            self.assertTrue(Path(path).read_bytes().startswith(b"%PDF"))

    def test_empty_database_still_exports(self):
        empty = Store(SqliteDB())
        page = SimpleNamespace(store=empty, settings=SettingsService(empty), current_user=self.user)
        RP = self.pages.ReportsPage
        page.builder = lambda: RP.builder(page)
        page._meta = lambda scope="": RP._meta(page, scope)
        doc = RP._detailed_document(page)
        with tempfile.TemporaryDirectory() as d:
            write_docx(doc, os.path.join(d, "e.docx"))
            write_xlsx(doc, os.path.join(d, "e.xlsx"))


if __name__ == "__main__":
    unittest.main()
