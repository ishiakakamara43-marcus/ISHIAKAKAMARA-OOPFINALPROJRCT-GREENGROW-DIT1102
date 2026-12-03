"""Print-ready PDF and Word (DOCX) documents for every GreenGrow "Export" button.

One neutral document model (`ExportDoc`) is turned into either format, so every page produces the same
professional layout: a GreenGrow title block, who exported it and when, then the records.

* PDF  - drawn with Qt (QTextDocument + QPdfWriter): A4, repeated table headers, page numbers.
* DOCX - written directly as Office Open XML with the standard library (no extra package to install).

Nothing here touches the database or the screen, so it is easy to test.
"""
from __future__ import annotations

import html
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from xml.sax.saxutils import escape as _xml_escape

GREEN = "#14532D"
LIGHT = "#EAF5EE"
GRID = "#9DB5A5"
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


@dataclass
class Section:
    """One block of the document.

    kind = "table"   -> a grid: headers + rows (one row per record)
           "records" -> one 'Field / Value' card per record (shows every column in full)
           "facts"   -> a short two-column list (headers ignored, rows are [label, value])
           "text"    -> plain paragraphs only
    """
    heading: str = ""
    kind: str = "table"
    headers: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    record_title_col: int = 0        # which column names a record card ("records" kind)


@dataclass
class ExportDoc:
    title: str
    subtitle: str = ""
    meta: list[tuple[str, str]] = field(default_factory=list)
    sections: list[Section] = field(default_factory=list)
    landscape: bool = False
    polished_xlsx: bool = False      # Excel only: number formats (1,234.50 / 57.9%) and fit-to-width printing


def clean(value) -> str:
    """Printable text: no control characters (they would corrupt the XML / PDF)."""
    return _CTRL.sub("", "" if value is None else str(value))


def make_meta(user=None, count: int | None = None, scope: str = "", farm: str = "") -> list[tuple[str, str]]:
    meta: list[tuple[str, str]] = []
    if farm:
        meta.append(("Farm", farm))
    if user is not None:
        meta.append((("Exported by"), f"{getattr(user, 'full_name', '') or getattr(user, 'username', '')}"
                                      f" ({getattr(user, 'user_role', '')})"))
    meta.append(("Date", datetime.now().strftime("%d %B %Y, %H:%M")))
    if scope:
        meta.append(("Scope", scope))
    if count is not None:
        meta.append(("Records", str(count)))
    return meta


def wants_landscape(doc: ExportDoc) -> bool:
    """Wide tables are printed sideways so nothing is squeezed."""
    return doc.landscape or any(s.kind == "table" and len(s.headers) > 5 for s in doc.sections)


# =============================================================================== PDF ===
def _html(doc: ExportDoc) -> str:
    e = lambda v: html.escape(clean(v)).replace("\n", "<br>")           # noqa: E731
    out = [f"<html><body style=\"font-family:'Segoe UI','Helvetica',sans-serif; font-size:9pt; color:#1B2D21;\">"]
    out.append(f"<h1 style=\"color:{GREEN}; font-size:20pt; margin:0;\">GreenGrow</h1>")
    out.append(f"<p style=\"color:#647569; margin:0 0 6px 0;\">Farm Management System</p>")
    out.append(f"<h2 style=\"color:{GREEN}; font-size:15pt; margin:8px 0 2px 0;\">{e(doc.title)}</h2>")
    if doc.subtitle:
        out.append(f"<p style=\"color:#3A4F42; margin:0 0 6px 0;\">{e(doc.subtitle)}</p>")
    if doc.meta:
        out.append("<table cellspacing=\"0\" cellpadding=\"2\" style=\"margin-bottom:8px;\">")
        for k, v in doc.meta:
            out.append(f"<tr><td style=\"color:#647569;\"><b>{e(k)}:</b>&nbsp;&nbsp;</td><td>{e(v)}</td></tr>")
        out.append("</table>")
    out.append(f"<hr style=\"color:{GREEN};\">")
    for sec in doc.sections:
        if sec.heading:
            out.append(f"<h3 style=\"color:{GREEN}; font-size:12pt; margin:14px 0 4px 0;\">{e(sec.heading)}</h3>")
        for p in sec.paragraphs:
            out.append(f"<p style=\"margin:2px 0 6px 0;\">{e(p)}</p>")
        if sec.kind == "table":
            out.append(_html_table(sec, e))
        elif sec.kind == "records":
            for n, row in enumerate(sec.rows, start=1):
                name = row[sec.record_title_col] if sec.record_title_col < len(row) else ""
                out.append(f"<p style=\"margin:10px 0 2px 0;\"><b style=\"color:{GREEN};\">Record {n}"
                           f"{' - ' + e(name) if name else ''}</b></p>")
                out.append("<table width=\"100%\" border=\"1\" cellspacing=\"0\" cellpadding=\"4\" "
                           f"style=\"border-color:{GRID};\">")
                for h, v in zip(sec.headers, row):
                    out.append(f"<tr><td width=\"30%\" bgcolor=\"{LIGHT}\"><b>{e(h)}</b></td><td>{e(v) or '&mdash;'}</td></tr>")
                out.append("</table>")
        elif sec.kind == "facts":
            out.append("<table width=\"100%\" border=\"1\" cellspacing=\"0\" cellpadding=\"4\" "
                       f"style=\"border-color:{GRID};\">")
            for row in sec.rows:
                out.append(f"<tr><td width=\"45%\" bgcolor=\"{LIGHT}\"><b>{e(row[0])}</b></td>"
                           f"<td>{e(row[1]) if len(row) > 1 else ''}</td></tr>")
            out.append("</table>")
    out.append("</body></html>")
    return "".join(out)


def _html_table(sec: Section, e) -> str:
    if not sec.rows:
        return "<p style=\"color:#647569;\">No records.</p>"
    n = len(sec.headers)
    out = ["<table width=\"100%\" border=\"1\" cellspacing=\"0\" cellpadding=\"4\" "
           f"style=\"border-color:{GRID};\"><thead><tr>"]
    for h in sec.headers:
        out.append(f"<th bgcolor=\"{GREEN}\" align=\"left\"><font color=\"#FFFFFF\">{e(h)}</font></th>")
    out.append("</tr></thead>")
    for i, row in enumerate(sec.rows):
        bg = " bgcolor=\"#F6FAF7\"" if i % 2 else ""
        cells = list(row) + [""] * (n - len(row))
        out.append("<tr>" + "".join(f"<td{bg} valign=\"top\">{e(c) or '&mdash;'}</td>" for c in cells[:n]) + "</tr>")
    out.append("</table>")
    return "".join(out)


def write_pdf(doc: ExportDoc, path: str) -> None:
    """A4 PDF with page numbers. Raises on failure (the caller shows the message)."""
    from PyQt6.QtCore import QMarginsF, QRectF, QSizeF
    from PyQt6.QtGui import QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QTextDocument, QColor

    writer = QPdfWriter(path)
    writer.setResolution(96)
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageOrientation(QPageLayout.Orientation.Landscape if wants_landscape(doc)
                              else QPageLayout.Orientation.Portrait)
    writer.setPageMargins(QMarginsF(14, 14, 14, 18), QPageLayout.Unit.Millimeter)
    writer.setTitle(clean(doc.title))
    writer.setCreator("GreenGrow")

    text = QTextDocument()
    text.setDefaultFont(QFont("Segoe UI", 9))
    text.documentLayout().setPaintDevice(writer)
    rect = writer.pageLayout().paintRectPixels(writer.resolution())
    page_w, page_h = float(rect.width()), float(rect.height())
    text.setPageSize(QSizeF(page_w, page_h))
    text.setHtml(_html(doc))

    pages = max(1, text.pageCount())
    painter = QPainter(writer)
    try:
        for n in range(pages):
            if n:
                writer.newPage()
            painter.save()
            painter.translate(0, -n * page_h)
            text.drawContents(painter, QRectF(0, n * page_h, page_w, page_h))
            painter.restore()
            painter.save()
            painter.setPen(QColor("#647569"))
            painter.setFont(QFont("Segoe UI", 7))
            foot = QRectF(0, page_h + 6, page_w, 14)
            painter.drawText(foot, int(0x0001 | 0x0080), "GreenGrow Farm Management")      # AlignLeft | AlignVCenter
            painter.drawText(foot, int(0x0002 | 0x0080), f"Page {n + 1} of {pages}")      # AlignRight | AlignVCenter
            painter.restore()
    finally:
        painter.end()


# ============================================================================== DOCX ===
_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')


def _x(v) -> str:
    return _xml_escape(clean(v))


def _p(text: str, *, bold=False, size=18, color="1B2D21", after=60, before=0, keep_next=False, align="") -> str:
    ppr = f'<w:spacing w:before="{before}" w:after="{after}"/>'
    if keep_next:
        ppr = "<w:keepNext/>" + ppr
    if align:
        ppr += f'<w:jc w:val="{align}"/>'
    rpr = f'<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/>{"<w:b/>" if bold else ""}' \
          f'<w:color w:val="{color}"/><w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    runs = []
    for i, line in enumerate(clean(text).split("\n")):
        br = "<w:br/>" if i else ""
        runs.append(f'<w:r><w:rPr>{rpr}</w:rPr>{br}<w:t xml:space="preserve">{_xml_escape(line)}</w:t></w:r>')
    return f"<w:p><w:pPr>{ppr}</w:pPr>{''.join(runs)}</w:p>"


def _cell(text: str, width: int, *, bold=False, fill="", color="1B2D21", size=17) -> str:
    shade = f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else ""
    return (f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>{shade}</w:tcPr>'
            + _p(text or "—", bold=bold, size=size, color=color, after=20, before=20) + "</w:tc>")


def _tbl(col_widths: list[int], header: list[str] | None, rows: list[list[str]], *, first_col_bold=False) -> str:
    borders = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="{GRID[1:]}"/>'
                      for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    out = [f'<w:tbl><w:tblPr><w:tblW w:w="{sum(col_widths)}" w:type="dxa"/><w:tblBorders>{borders}</w:tblBorders>'
           '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="70" w:type="dxa"/><w:right w:w="70" w:type="dxa"/>'
           '</w:tblCellMar></w:tblPr><w:tblGrid>'
           + "".join(f'<w:gridCol w:w="{w}"/>' for w in col_widths) + "</w:tblGrid>"]
    if header:
        out.append('<w:tr><w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>'
                   + "".join(_cell(h, w, bold=True, fill=GREEN[1:], color="FFFFFF") for h, w in zip(header, col_widths))
                   + "</w:tr>")
    for i, row in enumerate(rows):
        cells = list(row) + [""] * (len(col_widths) - len(row))
        out.append("<w:tr><w:trPr><w:cantSplit/></w:trPr>" + "".join(
            _cell(c, w, bold=(first_col_bold and j == 0), fill=(LIGHT[1:] if first_col_bold and j == 0 else
                                                                  ("F6FAF7" if i % 2 and not first_col_bold else "")))
            for j, (c, w) in enumerate(zip(cells, col_widths))) + "</w:tr>")
    out.append("</w:tbl>")
    return "".join(out)


def _widths(headers: list[str], rows: list[list[str]], total: int) -> list[int]:
    """Column widths proportional to the longest text in each column (bounded so none is crushed)."""
    n = max(1, len(headers))
    weights = []
    for i in range(n):
        longest = max([len(clean(headers[i]))] + [min(len(clean(r[i])), 60) for r in rows if i < len(r)] or [4])
        weights.append(max(6, min(longest, 40)))
    s = sum(weights)
    w = [max(int(total * x / s), 700) for x in weights]
    w[-1] += total - sum(w)
    return w


def _document_xml(doc: ExportDoc) -> str:
    land = wants_landscape(doc)
    page_w, page_h = (16838, 11906) if land else (11906, 16838)
    margin = 800
    usable = page_w - 2 * margin
    body = [_p("GreenGrow", bold=True, size=40, color=GREEN[1:], after=0),
            _p("Farm Management System", size=18, color="647569", after=120),
            _p(doc.title, bold=True, size=30, color=GREEN[1:], after=40)]
    if doc.subtitle:
        body.append(_p(doc.subtitle, size=19, color="3A4F42", after=80))
    if doc.meta:
        body.append(_tbl([1800, usable - 1800 if usable > 1800 else 4000], None,
                         [[f"{k}", v] for k, v in doc.meta], first_col_bold=True).replace(
                             f'w:fill="{LIGHT[1:]}"', 'w:fill="FFFFFF"'))
    body.append(_p("", after=60))
    for sec in doc.sections:
        if sec.heading:
            body.append(_p(sec.heading, bold=True, size=24, color=GREEN[1:], before=200, after=80, keep_next=True))
        for para in sec.paragraphs:
            body.append(_p(para, size=18, after=80))
        if sec.kind == "table":
            if sec.rows:
                body.append(_tbl(_widths(sec.headers, sec.rows, usable), sec.headers, sec.rows))
            else:
                body.append(_p("No records.", size=18, color="647569"))
        elif sec.kind == "records":
            label_w = int(usable * 0.30)
            for n, row in enumerate(sec.rows, start=1):
                name = row[sec.record_title_col] if sec.record_title_col < len(row) else ""
                body.append(_p(f"Record {n}" + (f" - {name}" if name else ""), bold=True, size=20,
                               color=GREEN[1:], before=160, after=40, keep_next=True))
                body.append(_tbl([label_w, usable - label_w], None,
                                 [[h, v] for h, v in zip(sec.headers, row)], first_col_bold=True))
        elif sec.kind == "facts":
            label_w = int(usable * 0.45)
            body.append(_tbl([label_w, usable - label_w], None,
                             [[r[0], r[1] if len(r) > 1 else ""] for r in sec.rows], first_col_bold=True))
        body.append(_p("", after=40))
    orient = ' w:orient="landscape"' if land else ""
    sect = (f'<w:sectPr><w:footerReference w:type="default" r:id="rId2"/>'
            f'<w:pgSz w:w="{page_w}" w:h="{page_h}"{orient}/>'
            f'<w:pgMar w:top="{margin}" w:right="{margin}" w:bottom="{margin + 200}" w:left="{margin}" '
            'w:header="400" w:footer="400" w:gutter="0"/></w:sectPr>')
    return (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {_NS}><w:body>'
            + "".join(body) + sect + "</w:body></w:document>")


_FOOTER = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr {_NS}><w:p><w:pPr>'
           '<w:pBdr><w:top w:val="single" w:sz="4" w:space="4" w:color="9DB5A5"/></w:pBdr>'
           '<w:tabs><w:tab w:val="right" w:pos="9000"/></w:tabs></w:pPr>'
           '<w:r><w:rPr><w:color w:val="647569"/><w:sz w:val="15"/></w:rPr><w:t xml:space="preserve">GreenGrow Farm Management</w:t></w:r>'
           '<w:r><w:rPr><w:color w:val="647569"/><w:sz w:val="15"/></w:rPr><w:tab/><w:t xml:space="preserve">Page </w:t></w:r>'
           '<w:r><w:rPr><w:color w:val="647569"/><w:sz w:val="15"/></w:rPr><w:fldChar w:fldCharType="begin"/></w:r>'
           '<w:r><w:rPr><w:color w:val="647569"/><w:sz w:val="15"/></w:rPr><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
           '<w:r><w:rPr><w:color w:val="647569"/><w:sz w:val="15"/></w:rPr><w:fldChar w:fldCharType="separate"/></w:r>'
           '<w:r><w:rPr><w:color w:val="647569"/><w:sz w:val="15"/></w:rPr><w:t>1</w:t></w:r>'
           '<w:r><w:rPr><w:color w:val="647569"/><w:sz w:val="15"/></w:rPr><w:fldChar w:fldCharType="end"/></w:r>'
           "</w:p></w:ftr>")

_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
    '</Types>')
_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
         '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
         '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
         '</Relationships>')
_DOC_RELS = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
             '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
             '</Relationships>')
_STYLES = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles {_NS}><w:docDefaults><w:rPrDefault><w:rPr>'
           '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="18"/><w:szCs w:val="18"/>'
           '</w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="60"/></w:pPr></w:pPrDefault></w:docDefaults>'
           '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>')


def write_docx(doc: ExportDoc, path: str) -> None:
    """Word document (opens in Word, LibreOffice, Google Docs). Raises on failure."""
    core = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            f'<dc:title>{_x(doc.title)}</dc:title><dc:creator>GreenGrow</dc:creator>'
            f'<dcterms:created xsi:type="dcterms:W3CDTF">{datetime.utcnow():%Y-%m-%dT%H:%M:%SZ}</dcterms:created>'
            '</cp:coreProperties>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _CONTENT_TYPES)
        zf.writestr("_rels/.rels", _RELS)
        zf.writestr("word/document.xml", _document_xml(doc))
        zf.writestr("word/_rels/document.xml.rels", _DOC_RELS)
        zf.writestr("word/footer1.xml", _FOOTER)
        zf.writestr("word/styles.xml", _STYLES)
        zf.writestr("docProps/core.xml", core)


# ============================================================================== XLSX ===
# Excel workbook written directly as Office Open XML (standard library only, like the DOCX writer above).
# "Summary" sheet = title, who/when, facts and notes; every table / records section gets its own sheet.
_NUM = re.compile(r"-?(0|[1-9]\d{0,14})(\.\d+)?")
_THOUSANDS = re.compile(r"-?\d{1,3}(,\d{3})+(\.\d+)?")
_PCT = re.compile(r"-?(0|[1-9]\d{0,3})(\.\d+)?%")


def _col(n: int) -> str:
    name = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        name = chr(65 + r) + name
    return name


def _num_style(text: str, had_commas: bool) -> int:
    """Polished mode: the Excel number format that shows a figure the way the app wrote it (decimals, thousands)."""
    decimals = len(text.split(".")[1]) if "." in text else 0
    if decimals >= 2:
        return 6 if had_commas else 8       # #,##0.00 / 0.00
    if decimals == 1:
        return 7 if had_commas else 9       # #,##0.0 / 0.0
    return 10 if had_commas else 0          # #,##0 / General


def _xcell(ref: str, value, style: int = 0, polished: bool = False) -> str:
    """One worksheet cell: real numbers and percentages stay numeric so Excel can sort and add them up."""
    text = clean(value)
    had_commas = False
    if _THOUSANDS.fullmatch(text):
        text = text.replace(",", "")
        had_commas = True
    if text and _NUM.fullmatch(text):
        fmt = style or (_num_style(text, had_commas) if polished else 0)
        return f'<c r="{ref}" s="{fmt}"><v>{text}</v></c>'
    if text and _PCT.fullmatch(text):
        fmt = style or (5 if polished and "." in text else 4)
        return f'<c r="{ref}" s="{fmt}"><v>{float(text[:-1]) / 100}</v></c>'
    return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{_xml_escape(text)}</t></is></c>'


def _sheet_xml(rows: list[tuple[int, list]], widths: list[int], freeze: bool, filter_to: str = "",
               polished: bool = False) -> str:
    """rows = [(style_for_first_cell_group, cells)] where cells are (value, style)."""
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
    if polished:
        out.append('<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>')
    if freeze:
        out.append('<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" '
                   'state="frozen"/></sheetView></sheetViews>')
    out.append("<cols>" + "".join(f'<col min="{i + 1}" max="{i + 1}" width="{w}" customWidth="1"/>'
                                  for i, w in enumerate(widths)) + "</cols><sheetData>")
    for r, (_, cells) in enumerate(rows, start=1):
        out.append(f'<row r="{r}">' + "".join(_xcell(f"{_col(c)}{r}", v, s, polished) for c, (v, s) in enumerate(cells)) + "</row>")
    out.append("</sheetData>")
    if filter_to:
        out.append(f'<autoFilter ref="{filter_to}"/>')
    if polished:      # print every sheet one page wide, landscape A4
        out.append('<pageMargins left="0.5" right="0.5" top="0.6" bottom="0.6" header="0.3" footer="0.3"/>'
                   '<pageSetup paperSize="9" orientation="landscape" fitToWidth="1" fitToHeight="0"/>')
    out.append("</worksheet>")
    return "".join(out)


def _widths_for(headers: list[str], rows: list[list[str]]) -> list[int]:
    n = max([len(headers)] + [len(r) for r in rows] or [1])
    widths = []
    for c in range(n):
        longest = max([len(clean(headers[c])) if c < len(headers) else 0] +
                      [len(clean(r[c])) for r in rows if c < len(r)])
        widths.append(max(10, min(60, longest + 3)))
    return widths


def _sheet_name(raw: str, used: set[str]) -> str:
    base = re.sub(r"[\[\]:*?/\\]", " ", clean(raw)).strip()[:28] or "Sheet"
    name, i = base, 2
    while name.lower() in used:
        name = f"{base[:25]} {i}"
        i += 1
    used.add(name.lower())
    return name


def write_xlsx(doc: ExportDoc, path: str) -> None:
    used: set[str] = set()
    sheets: list[tuple[str, str]] = []                       # (name, xml)

    # --- Summary sheet: title, meta, facts, paragraphs
    srows: list[tuple[int, list]] = [(0, [(doc.title, 1)])]
    if doc.subtitle:
        srows.append((0, [(doc.subtitle, 0)]))
    srows.append((0, []))
    for k, v in doc.meta:
        srows.append((0, [(k, 2), (v, 0)]))
    for sec in doc.sections:
        if sec.kind not in ("facts", "text"):
            continue
        srows.append((0, []))
        if sec.heading:
            srows.append((0, [(sec.heading, 1)]))
        for row in sec.rows:
            srows.append((0, [(row[0], 2), (row[1] if len(row) > 1 else "", 0)]))
        for p in sec.paragraphs:
            srows.append((0, [(p, 0)]))
    sheets.append((_sheet_name("Summary", used), _sheet_xml(srows, [44, 60], False, "", doc.polished_xlsx)))

    # --- one sheet per table / records section
    for sec in doc.sections:
        if sec.kind not in ("table", "records"):
            continue
        rows = [(0, [(h, 3) for h in sec.headers])] + [(0, [(v, 0) for v in r]) for r in sec.rows]
        last = f"{_col(max(0, len(sec.headers) - 1))}{len(rows)}"
        sheets.append((_sheet_name(sec.heading or "Data", used),
                       _sheet_xml(rows, _widths_for(sec.headers, sec.rows), True, f"A1:{last}", doc.polished_xlsx)))

    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<numFmts count="3"><numFmt numFmtId="164" formatCode="#,##0.0"/><numFmt numFmtId="165" formatCode="0.0"/>'
        '<numFmt numFmtId="166" formatCode="0.0%"/></numFmts>'
        '<fonts count="4"><font><sz val="10"/><name val="Calibri"/></font>'
        '<font><b/><sz val="14"/><color rgb="FF14532D"/><name val="Calibri"/></font>'
        '<font><b/><sz val="10"/><color rgb="FF3A4F42"/><name val="Calibri"/></font>'
        '<font><b/><sz val="10"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts>'
        '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF14532D"/><bgColor indexed="64"/></patternFill></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="11">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        '<xf numFmtId="0" fontId="3" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1" applyAlignment="1">'
        '<alignment vertical="center" wrapText="1"/></xf>'
        '<xf numFmtId="9" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="166" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="4" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="2" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="165" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '<xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
        '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml",
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                    '<Default Extension="xml" ContentType="application/xml"/>'
                    '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                    '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                    + "".join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                              for i in range(1, len(sheets) + 1)) + "</Types>")
        zf.writestr("_rels/.rels",
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                    '</Relationships>')
        zf.writestr("xl/workbook.xml",
                    f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook {ns} {rel}><sheets>'
                    + "".join(f'<sheet name="{_xml_escape(n, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
                              for i, (n, _) in enumerate(sheets, start=1)) + "</sheets></workbook>")
        zf.writestr("xl/_rels/workbook.xml.rels",
                    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    + "".join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
                              for i in range(1, len(sheets) + 1))
                    + f'<Relationship Id="rId{len(sheets) + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                    '</Relationships>')
        zf.writestr("xl/styles.xml", styles)
        for i, (_, xml) in enumerate(sheets, start=1):
            zf.writestr(f"xl/worksheets/sheet{i}.xml", xml)
