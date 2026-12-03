"""GreenGrow Qt Style Sheet matching the 14 reference UI designs."""
from __future__ import annotations

GREEN = "#169B46"
GREEN_BRIGHT = "#22C55E"
DARK_GREEN = "#14532D"
MINT_BG = "#F3F8F4"
BORDER = "#DCE8DF"

STYLE = """
* {
    font-family: 'Segoe UI', Tahoma, 'DejaVu Sans', sans-serif;
    font-size: 9.5pt;
    color: #1F2E24;
}
QMainWindow, QWidget#page, QWidget#root, QScrollArea {
    background: #F3F8F4;
}
QScrollArea > QWidget > QWidget {
    background: #F3F8F4;
}

/* ---- Sidebar ---- */
QFrame#sidebar {
    background: #FFFFFF;
    border-right: 1px solid #DFECE3;
}
QLabel#brand {
    font-size: 16pt;
    font-weight: 800;
    color: #14532D;
    background: transparent;
}
QLabel#tagline {
    color: #5C6F62;
    font-size: 7.5pt;
    background: transparent;
}
QListWidget#nav {
    border: none;
    background: transparent;
    outline: 0;
}
QListWidget#nav::item {
    padding: 8px 12px;
    border-radius: 9px;
    margin: 2px 6px;
    color: #24382B;
    font-weight: 500;
}
QListWidget#nav::item:hover {
    background: #EAF7EE;
    color: #14532D;
}
QListWidget#nav::item:selected {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #149342, stop:1 #2AC95E);
    color: #FFFFFF;
    font-weight: 700;
}

QListWidget#nav::item:selected:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #117D38, stop:1 #25B953);
    color: #FFFFFF;
}

/* ---- Top Bar ---- */
QFrame#topbar {
    background: rgba(255, 255, 255, 0.92);
    border-bottom: 1px solid #DFECE3;
}
QLineEdit#globalSearch {
    background: #FFFFFF;
    border: 1px solid #D5E4DA;
    border-radius: 17px;
    padding: 6px 14px;
    min-height: 22px;
    color: #1F2E24;
}
QLineEdit#globalSearch:focus {
    border: 2px solid #169B46;
}
QPushButton#topPill {
    background: #FFFFFF;
    border: 1px solid #D5E4DA;
    border-radius: 16px;
    padding: 5px 12px;
    font-weight: 600;
    color: #24382B;
}
QPushButton#topPill:hover {
    background: #EAF7EE;
    border-color: #169B46;
}

/* ---- Inputs ---- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QDateTimeEdit, QPlainTextEdit {
    background: #FFFFFF;
    border: 1px solid #D5E4DA;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 20px;
}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover,
QDateEdit:hover, QDateTimeEdit:hover, QPlainTextEdit:hover {
    border-color: #8CC9A1;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QDateEdit:focus, QDateTimeEdit:focus, QPlainTextEdit:focus {
    border: 2px solid #169B46;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}

/* ---- Buttons ---- */
QPushButton {
    background: #FFFFFF;
    border: 1px solid #D5E4DA;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
    color: #24382B;
}
QPushButton:hover {
    background: #EAF7EE;
    border-color: #169B46;
}
QPushButton:pressed {
    background: #D5EEDD;
    border-color: #127C37;
}
QPushButton:disabled {
    background: #F1F4F2;
    color: #97A69B;
    border-color: #E2E8E4;
}
QPushButton:focus {
    border: 2px solid #169B46;
}
QPushButton#primary {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #158A3E, stop:1 #22B854);
    color: #FFFFFF;
    border: none;
    font-weight: 700;
}
QPushButton#primary:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #117032, stop:1 #1B9E46);
}
QPushButton#primary:pressed {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0D5A28, stop:1 #137F3A);
}
QPushButton#primary:disabled {
    background: #A5D5B6;
    color: #F4FAF6;
}
QPushButton#danger {
    color: #C93636;
    background: #FFF6F6;
    border: 1px solid #F3C4C4;
}
QPushButton#danger:hover {
    background: #FDE5E5;
    border-color: #D64545;
}
QPushButton#chip {
    background: #FFFFFF;
    border: 1px solid #D5E4DA;
    border-radius: 14px;
    padding: 5px 13px;
    font-size: 9pt;
    font-weight: 600;
    color: #2E4234;
}
QPushButton#chip:hover {
    background: #EAF7EE;
    border-color: #169B46;
}
QPushButton#chip[active="true"] {
    background: #169B46;
    color: #FFFFFF;
    border-color: #169B46;
}
QPushButton#cardViewBtn {
    background: #169B46;
    color: #FFFFFF;
    border: none;
    border-radius: 7px;
    padding: 5px 10px;
    font-size: 8.5pt;
    font-weight: 700;
}
QPushButton#cardViewBtn:hover {
    background: #127C37;
}
QPushButton#cardViewBtn:pressed {
    background: #0E6029;
}
QPushButton#cardEditBtn {
    background: #EAF3FC;
    color: #1D5FA7;
    border: 1px solid #CFE3F9;
    border-radius: 7px;
    padding: 5px 10px;
    font-size: 8.5pt;
    font-weight: 700;
}
QPushButton#cardEditBtn:hover {
    background: #D8EAFB;
    border-color: #8DBDF0;
}
QPushButton#cardEditBtn:pressed {
    background: #C3DDF8;
}
QPushButton#linkBtn {
    background: transparent;
    border: none;
    color: #169B46;
    font-weight: 700;
    padding: 2px 6px;
}
QPushButton#linkBtn:hover {
    color: #116D31;
    text-decoration: underline;
}

/* ---- Panels & Cards ---- */
QFrame#panel {
    background: #FFFFFF;
    border: 1px solid #E1ECE4;
    border-radius: 14px;
}
QFrame#subcard {
    background: #FAFDFB;
    border: 1px solid #E3EEE6;
    border-radius: 12px;
}
QFrame#subcard:hover {
    background: #F1FAF4;
    border: 1px solid #8FD2A6;
}
QFrame#dangerPanel {
    background: #FFF6F6;
    border: 1px solid #F5CACA;
    border-radius: 14px;
}
QFrame#stat {
    background: #FFFFFF;
    border: 1px solid #E1ECE4;
    border-radius: 14px;
}
QFrame#stat[tone="green"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #149342, stop:1 #2AC75E);
    border: none;
}
QFrame#stat[tone="green"] QLabel { color: #FFFFFF; }
QFrame#stat[tone="emerald"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #127B38, stop:1 #1EAB4F);
    border: none;
}
QFrame#stat[tone="emerald"] QLabel { color: #FFFFFF; }
QFrame#stat[tone="green"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #17A04B, stop:1 #38D56F);
}
QFrame#stat[tone="emerald"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #14903F, stop:1 #25C25C);
}
QFrame#stat[tone="peach"]  { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FFF6E8, stop:1 #FDE8CB); border: 1px solid #F6D9B0; }
QFrame#stat[tone="mint"]   { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #EAFAF0, stop:1 #D3F3DF); border: 1px solid #BFE9CF; }
QFrame#stat[tone="blue"]   { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #EAF4FF, stop:1 #D3E6FB); border: 1px solid #BBD7F5; }
QFrame#stat[tone="pink"]   { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #FFEBEE, stop:1 #FBD3D9); border: 1px solid #F3B9C2; }
QFrame#stat[tone="lime"]   { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F7FBE3, stop:1 #E6F2B8); border: 1px solid #D4E59A; }
QFrame#stat[tone="purple"] { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F5EFFE, stop:1 #E3D6FA); border: 1px solid #CFBBF3; }
QFrame#stat[tone="ocean"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #1E3A8A, stop:0.55 #1D4ED8, stop:1 #2F6FEB);
    border: 1px solid #1E40AF;
}
QFrame#stat[tone="ocean"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #23439B, stop:0.55 #2358E0, stop:1 #3F7BF0);
    border: 1px solid #FBBF24;
}
QFrame#stat[tone="ocean"] QLabel#statTitle { color: #DBEAFE; }
QFrame#stat[tone="ocean"] QLabel#statValue,
QFrame#stat[tone="ocean"] QLabel#statValueCompact { color: #FFFFFF; }
QFrame#stat[tone="ocean"] QLabel#statSub { color: #FDE68A; }
QFrame#stat[tone="peach"]:hover  { border: 1px solid #EBB36B; }
QFrame#stat[tone="mint"]:hover   { border: 1px solid #5FCB8C; }
QFrame#stat[tone="blue"]:hover   { border: 1px solid #6BA6EA; }
QFrame#stat[tone="pink"]:hover   { border: 1px solid #E88496; }
QFrame#stat[tone="lime"]:hover   { border: 1px solid #A9CC4A; }
QFrame#stat[tone="purple"]:hover { border: 1px solid #A685EA; }
QFrame#stat[tone="peach"] QLabel#statSub  { color: #B45309; }
QFrame#stat[tone="mint"] QLabel#statSub   { color: #15803D; }
QFrame#stat[tone="blue"] QLabel#statSub   { color: #1D4ED8; }
QFrame#stat[tone="pink"] QLabel#statSub   { color: #BE123C; }
QFrame#stat[tone="lime"] QLabel#statSub   { color: #4D7C0F; }
QFrame#stat[tone="purple"] QLabel#statSub { color: #6D28D9; }

QLabel#statTitle { font-size: 8.5pt; font-weight: 600; color: #3D5245; background: transparent; }
QLabel#statValue { font-size: 16pt; font-weight: 800; color: #122419; background: transparent; }
QLabel#statValueCompact { font-size: 13.5pt; font-weight: 800; color: #122419; background: transparent; }
QLabel#statSub   { font-size: 7.5pt; font-weight: 600; color: #169B46; background: transparent; }
QFrame#stat[tone="green"] QLabel#statTitle,
QFrame#stat[tone="green"] QLabel#statValue,
QFrame#stat[tone="green"] QLabel#statValueCompact,
QFrame#stat[tone="green"] QLabel#statSub,
QFrame#stat[tone="emerald"] QLabel#statTitle,
QFrame#stat[tone="emerald"] QLabel#statValue,
QFrame#stat[tone="emerald"] QLabel#statValueCompact,
QFrame#stat[tone="emerald"] QLabel#statSub {
    color: #FFFFFF;
}

QCheckBox {
    spacing: 7px;
    background: transparent;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1.5px solid #9CB5A5;
    background: #FFFFFF;
}
QCheckBox::indicator:hover {
    border-color: #169B46;
}
QCheckBox::indicator:checked {
    background: #169B46;
    border-color: #169B46;
}

QLabel#panelTitle { font-size: 11pt; font-weight: 700; color: #142B1D; background: transparent; }
QLabel#pageTitle  { font-size: 16pt; font-weight: 800; color: #14532D; background: transparent; }
QLabel#muted      { color: #647569; font-size: 8.5pt; background: transparent; }
QLabel#metric     { font-size: 14pt; font-weight: 800; color: #14532D; background: transparent; }

/* ---- Status Badges ---- */
QLabel#badge {
    border-radius: 10px;
    padding: 3px 9px;
    font-size: 8pt;
    font-weight: 700;
}
QLabel#badge[variant="green"]  { background: #DCF6E5; color: #146C34; }
QLabel#badge[variant="blue"]   { background: #DDECFB; color: #1C5FA6; }
QLabel#badge[variant="amber"]  { background: #FEF0D7; color: #B46308; }
QLabel#badge[variant="red"]    { background: #FDE2E2; color: #BD2B2B; }
QLabel#badge[variant="purple"] { background: #EDE3FC; color: #6836B8; }
QLabel#badge[variant="gray"]   { background: #E9EFEA; color: #4A5B50; }

/* ---- Progress Bar ---- */
QProgressBar {
    background: #E4EDE7;
    border: none;
    border-radius: 4px;
    max-height: 8px;
    min-height: 8px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #169B46, stop:1 #2AC75E);
    border-radius: 4px;
}

/* ---- Quick Actions ---- */
QPushButton#quickTile {
    border: 1px solid transparent;
    border-radius: 12px;
    padding: 12px 8px;
    font-weight: 700;
    font-size: 9pt;
    color: #163020;
}
QPushButton#quickTile:hover { border: 1px solid #169B46; }
QPushButton#quickTile:pressed { border: 1px solid #0F6A2E; }
QPushButton#quickTile[tone="mint"]   { background: #E2F7E9; }
QPushButton#quickTile[tone="mint"]:hover { background: #CBEFD8; }
QPushButton#quickTile[tone="peach"]  { background: #FEF1DF; }
QPushButton#quickTile[tone="peach"]:hover { background: #FCE1BF; }
QPushButton#quickTile[tone="blue"]   { background: #E1EFFD; }
QPushButton#quickTile[tone="blue"]:hover { background: #C8E1FA; }
QPushButton#quickTile[tone="purple"] { background: #EFE7FC; }
QPushButton#quickTile[tone="purple"]:hover { background: #DECFF9; }
QPushButton#quickTile[tone="pink"]   { background: #FDE4E7; }
QPushButton#quickTile[tone="pink"]:hover { background: #FACBD1; }
QPushButton#quickTile[tone="teal"]   { background: #DFF5F3; }
QPushButton#quickTile[tone="teal"]:hover { background: #C5EAE6; }

/* ---- Tables ---- */
QTableWidget {
    background: #FFFFFF;
    border: 1px solid #E1ECE4;
    border-radius: 10px;
    gridline-color: #EEF4F0;
    alternate-background-color: #F8FCF9;
    selection-background-color: #DFF5E7;
    selection-color: #14532D;
    outline: 0;
}
QTableWidget::item {
    padding: 6px 8px;
}
QTableWidget::item:hover {
    background: #EEF8F1;
}
QTableWidget::item:selected:hover {
    background: #CDEFD9;
    color: #14532D;
}
QHeaderView::section {
    background: #EAF7EE;
    color: #14532D;
    padding: 8px 8px;
    border: none;
    border-bottom: 1px solid #D5E8DB;
    font-weight: 700;
    font-size: 9pt;
}

/* ---- Text & Status ---- */
QTextEdit {
    background: #FFFFFF;
    border: 1px solid #E1ECE4;
    border-radius: 10px;
    padding: 10px;
    font-family: Consolas, 'DejaVu Sans Mono', 'Courier New', monospace;
    font-size: 9pt;
}
QStatusBar {
    background: #FFFFFF;
    border-top: 1px solid #DFECE3;
    color: #5C6F62;
    font-size: 8.5pt;
}

/* ---- Scrollbars ---- */
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background: #C4D9CB;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #92B99F;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: transparent;
    height: 8px;
}
QScrollBar::handle:horizontal {
    background: #C4D9CB;
    border-radius: 4px;
}

/* ---- Calendar Cell ---- */
QFrame#calCell {
    background: #FFFFFF;
    border: 1px solid #E4EFE7;
    border-radius: 8px;
}
QFrame#calCell[today="true"] {
    background: #EDF9F1;
    border: 2px solid #169B46;
}
QFrame#calCell[selected="true"] {
    background: #E2F6E9;
    border: 2px solid #14532D;
}
QFrame#calCell[muted="true"] {
    background: #F8FAF9;
}

/* ---- Login Card ---- */
QFrame#loginCard {
    background: #FFFFFF;
    border-radius: 20px;
    border: 1px solid #DCE8DF;
}
"""
