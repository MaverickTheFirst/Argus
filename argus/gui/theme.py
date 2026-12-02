"""Visual theme, QSS stylesheet, and semantic status colors for the Argus GUI."""

CATEGORY_STYLES = {
    "Modified": ("#f87171", "#3b171b"),
    "Added": ("#38bdf8", "#0c2d3e"),
    "Deleted": ("#fb923c", "#3b1f0d"),
    "Renamed": ("#a78bfa", "#261b47"),
    "Metadata": ("#facc15", "#352b0b"),
    "Unreadable": ("#cbd5e1", "#1e293b"),
}

BANNER_STYLES = {
    "neutral": ("#94a3b8", "#1e293b", "#334155"),
    "clean": ("#4ade80", "#0d2e1b", "#166534"),
    "warning": ("#facc15", "#332609", "#854d0e"),
    "alert": ("#fca5a5", "#3b1116", "#b91c1c"),
    "error": ("#fdba74", "#3b1b0c", "#c2410c"),
}

APP_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #0f172a;
    color: #e2e8f0;
    font-family: "Inter", "Segoe UI", "Noto Sans", sans-serif;
    font-size: 13px;
}

QWidget {
    color: #e2e8f0;
}

QGroupBox {
    background-color: #111c33;
    border: 1px solid #23324d;
    border-radius: 8px;
    margin-top: 10px;
    padding: 12px 12px 10px 12px;
    font-weight: 600;
    color: #cbd5e1;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    color: #93c5fd;
}

QLineEdit, QPlainTextEdit, QListWidget, QComboBox {
    background-color: #0b1220;
    border: 1px solid #2b3b58;
    border-radius: 6px;
    padding: 6px 9px;
    color: #f1f5f9;
    selection-background-color: #2563eb;
}

QLineEdit:focus, QPlainTextEdit:focus, QListWidget:focus, QComboBox:focus {
    border: 1px solid #3b82f6;
}

QPushButton {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 7px 14px;
    color: #f8fafc;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #283548;
    border-color: #475569;
}

QPushButton:pressed {
    background-color: #162032;
}

QPushButton:disabled {
    background-color: #111827;
    border-color: #1f2937;
    color: #475569;
}

QPushButton#primaryButton {
    background-color: #2563eb;
    border-color: #3b82f6;
    color: #ffffff;
}

QPushButton#primaryButton:hover {
    background-color: #1d4ed8;
}

QPushButton#primaryButton:disabled {
    background-color: #1e293b;
    border-color: #243044;
    color: #64748b;
}

QPushButton#updateButton {
    background-color: #0f766e;
    border-color: #14b8a6;
    color: #ffffff;
}

QPushButton#updateButton:hover {
    background-color: #0d9488;
}

QPushButton#updateButton:disabled {
    background-color: #111827;
    border-color: #1f2937;
    color: #475569;
}

QPushButton[filterChip="true"] {
    background-color: #162238;
    border: 1px solid #283852;
    border-radius: 14px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 600;
    color: #cbd5e1;
}

QPushButton[filterChip="true"]:checked {
    background-color: #1d4ed8;
    border-color: #60a5fa;
    color: #ffffff;
}

QTabWidget::pane {
    border: 1px solid #23324d;
    border-radius: 8px;
    background-color: #111c33;
    top: -1px;
}

QTabBar::tab {
    background-color: #0b1220;
    border: 1px solid #23324d;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 8px 18px;
    margin-right: 4px;
    color: #94a3b8;
    font-weight: 600;
}

QTabBar::tab:selected {
    background-color: #111c33;
    color: #f8fafc;
    border-color: #334155;
}

QTableWidget {
    background-color: #0b1220;
    alternate-background-color: #0f192d;
    border: 1px solid #23324d;
    border-radius: 6px;
    gridline-color: #1b2840;
    selection-background-color: #1e3a5f;
    selection-color: #f8fafc;
}

QHeaderView::section {
    background-color: #162238;
    color: #93c5fd;
    border: none;
    border-bottom: 1px solid #2b3b58;
    border-right: 1px solid #1e2d48;
    padding: 7px 10px;
    font-weight: 600;
}

QProgressBar {
    background-color: #0b1220;
    border: 1px solid #23324d;
    border-radius: 4px;
    height: 8px;
    text-align: center;
}

QProgressBar::chunk {
    background-color: #3b82f6;
    border-radius: 3px;
}

QStatusBar {
    background-color: #0b1220;
    border-top: 1px solid #1e293b;
    color: #94a3b8;
}
"""
