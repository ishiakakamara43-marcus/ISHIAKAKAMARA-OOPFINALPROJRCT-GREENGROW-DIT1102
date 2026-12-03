import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.dom import minidom

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.docexport import ExportDoc, Section, clean, make_meta, wants_landscape, write_docx


def _doc(n=30, cols=7):
    heads = [f"Col{i}" for i in range(cols)]
    rows = [[f"r{r}c{c} <&>\x07" for c in range(cols)] for r in range(n)]
    return ExportDoc("Crops Report", "All records", make_meta(None, n, "All records", "Test & Farm"),
                     [Section("Crops", "table", heads, rows),
                      Section("Details", "records", heads, rows[:2]),
                      Section("Summary", "facts", rows=[["Total", "1.00"]], paragraphs=["- note"])])


class DocxTests(unittest.TestCase):
    def test_docx_is_valid_xml_and_complete(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.docx")
            write_docx(_doc(), path)
            with zipfile.ZipFile(path) as zf:
                self.assertIsNone(zf.testzip())
                for name in zf.namelist():
                    minidom.parseString(zf.read(name))              # every part is well-formed XML
                xml = zf.read("word/document.xml").decode("utf-8")
        self.assertIn("r29c6", xml)                                  # last row, last column: nothing cut off
        self.assertIn("Test &amp; Farm", xml)                        # escaped
        self.assertNotIn("\x07", xml)                                # control characters stripped
        self.assertIn('w:orient="landscape"', xml)                   # 7 columns print sideways

    def test_helpers(self):
        self.assertEqual(clean(None), "")
        self.assertFalse(wants_landscape(_doc(cols=3)))

    def test_pdf_when_qt_available(self):
        try:
            from PyQt6.QtWidgets import QApplication
            from app.services.docexport import write_pdf
        except Exception:
            self.skipTest("PyQt6 not installed")
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _app = QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.pdf")
            write_pdf(_doc(80), path)
            self.assertTrue(Path(path).read_bytes().startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()
