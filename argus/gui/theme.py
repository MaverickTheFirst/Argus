"""Modern dark-slate visual theme, QSS stylesheet, and semantic status colors."""

CATEGORY_STYLES = {
    "Modified": ("#fca5a5", "#3f151d"),
    "Added": ("#7dd3fc", "#0c2d42"),
    "Deleted": ("#fdba74", "#40200b"),
    "Renamed": ("#c4b5fd", "#291c4e"),
    "Metadata": ("#fde047", "#382c09"),
    "Unreadable": ("#cbd5e1", "#1e293b"),
}

BANNER_STYLES = {
    "neutral": ("#94a3b8", "#111827", "#1e293b", "#475569"),
    "clean": ("#4ade80", "#0b2217", "#14532d", "#22c55e"),
    "warning": ("#facc15", "#271e07", "#713f12", "#eab308"),
    "alert": ("#f87171", "#2c0f14", "#7f1d1d", "#ef4444"),
    "error": ("#fb923c", "#2d1609", "#7c2d12", "#f97316"),
}

STATUS_PILL_STYLES = {
    "neutral": ("#94a3b8", "#162032", "#263449"),
    "busy": ("#60a5fa", "#102342", "#2563eb"),
    "clean": ("#4ade80", "#0c281b", "#166534"),
    "warning": ("#facc15", "#2d2208", "#854d0e"),
    "alert": ("#fca5a5", "#381217", "#b91c1c"),
    "error": ("#fdba74", "#36180a", "#c2410c"),
}

APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #090d16;
    color: #e2e8f0;
    font-family: "Inter", "Segoe UI", "Ubuntu", "Noto Sans", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #e2e8f0;
}

/* Top Navigation / Brand Bar */
QFrame#topBar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0b1120, stop:0.5 #101b33, stop:1 #0b1120);
    border-bottom: 1px solid #1e293b;
}

QLabel#appTitle {
    color: #f8fafc;
    background: transparent;
}

QLabel#appSubtitle {
    color: #38bdf8;
    background: transparent;
}

QLabel#statusPill {
    border-radius: 11px;
    padding: 4px 12px;
    font-size: 11px;
    font-weight: 700;
}

/* Left Sidebar */
QFrame#sidebar {
    background-color: #0d1424;
    border-right: 1px solid #1e293b;
}

QFrame#card {
    background-color: #111a2e;
    border: 1px solid #1e2b45;
    border-radius: 10px;
}

QLabel#sectionHeader {
    color: #64748b;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1px;
}

QLabel#fieldLabel {
    color: #94a3b8;
    font-size: 12px;
    font-weight: 600;
}

QLabel#kpiValue {
    color: #f8fafc;
    font-size: 20px;
    font-weight: 700;
}

QLabel#monoValue {
    color: #cbd5e1;
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 12px;
}

/* Inputs */
QLineEdit, QPlainTextEdit, QListWidget, QComboBox {
    background-color: #090e1a;
    border: 1px solid #23314d;
    border-radius: 8px;
    padding: 7px 10px;
    color: #f1f5f9;
    selection-background-color: #2563eb;
}

QLineEdit:hover, QComboBox:hover {
    border-color: #33476e;
}

QLineEdit:focus, QPlainTextEdit:focus, QListWidget:focus, QComboBox:focus {
    border: 1px solid #3b82f6;
    background-color: #0b1222;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #111a2e;
    border: 1px solid #2b3b58;
    selection-background-color: #2563eb;
    color: #f1f5f9;
}

/* Buttons */
QPushButton {
    background-color: #172238;
    border: 1px solid #283854;
    border-radius: 8px;
    padding: 7px 14px;
    color: #e2e8f0;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #1f2e4a;
    border-color: #3b4f75;
    color: #ffffff;
}

QPushButton:pressed {
    background-color: #121b2d;
}

QPushButton:disabled {
    background-color: #0f1626;
    border-color: #1a2438;
    color: #475569;
}

QPushButton#iconButton {
    padding: 6px 10px;
    font-size: 12px;
    background-color: #131d33;
}

QPushButton#primaryButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563eb, stop:1 #1d4ed8);
    border: 1px solid #3b82f6;
    color: #ffffff;
}

QPushButton#primaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3b82f6, stop:1 #2563eb);
    border-color: #60a5fa;
}

QPushButton#primaryButton:disabled {
    background: #172033;
    border-color: #1e293b;
    color: #475569;
}

QPushButton#updateButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0d9488, stop:1 #0f766e);
    border: 1px solid #14b8a6;
    color: #ffffff;
}

QPushButton#updateButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #14b8a6, stop:1 #0d9488);
    border-color: #2dd4bf;
}

QPushButton#updateButton:disabled {
    background: #172033;
    border-color: #1e293b;
    color: #475569;
}

/* Filter Chips */
QPushButton[filterChip="true"] {
    background-color: #111a2e;
    border: 1px solid #22304a;
    border-radius: 15px;
    padding: 5px 13px;
    font-size: 12px;
    font-weight: 600;
    color: #94a3b8;
}

QPushButton[filterChip="true"]:hover {
    border-color: #3b4f75;
    color: #e2e8f0;
}

QPushButton[filterChip="true"]:checked {
    background-color: #1d4ed8;
    border-color: #60a5fa;
    color: #ffffff;
}

/* Tabs */
QTabWidget::pane {
    border: 1px solid #1e2b45;
    border-radius: 10px;
    background-color: #0e1628;
    top: -1px;
}

QTabBar::tab {
    background-color: transparent;
    border: 1px solid transparent;
    border-bottom: 2px solid transparent;
    padding: 9px 18px;
    margin-right: 6px;
    color: #64748b;
    font-weight: 700;
    font-size: 13px;
}

QTabBar::tab:hover {
    color: #cbd5e1;
}

QTabBar::tab:selected {
    color: #f8fafc;
    border-bottom: 2px solid #3b82f6;
}

/* Table */
QTableWidget {
    background-color: #090e1a;
    alternate-background-color: #0d1424;
    border: 1px solid #1e2b45;
    border-radius: 8px;
    gridline-color: transparent;
    selection-background-color: #172b4d;
    selection-color: #f8fafc;
    outline: 0;
}

QTableWidget::item {
    padding: 6px 10px;
    border-bottom: 1px solid #131d33;
}

QHeaderView::section {
    background-color: #111a2e;
    color: #94a3b8;
    border: none;
    border-bottom: 1px solid #1e2b45;
    padding: 9px 12px;
    font-size: 11px;
    font-weight: 700;
    text-transform: uppercase;
}

/* Progress Bar */
QProgressBar {
    background-color: #0b1120;
    border: none;
    height: 3px;
}

QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3b82f6, stop:1 #38bdf8);
}

/* Scrollbars */
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 2px;
}

QScrollBar::handle:vertical {
    background: #23314d;
    border-radius: 4px;
    min-height: 24px;
}

QScrollBar::handle:vertical:hover {
    background: #33476e;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}

QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 2px;
}

QScrollBar::handle:horizontal {
    background: #23314d;
    border-radius: 4px;
    min-width: 24px;
}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}

QStatusBar {
    background-color: #080c14;
    border-top: 1px solid #172033;
    color: #64748b;
    font-size: 12px;
}
"""
