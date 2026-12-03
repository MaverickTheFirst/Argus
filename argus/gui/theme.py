"""Dark and light visual themes, QSS stylesheet builder, and semantic status colors."""

THEME_DATA = {
    "dark": {
        "bg_window": "#090d16",
        "bg_topbar": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0b1120, stop:0.5 #101b33, stop:1 #0b1120)",
        "bg_sidebar": "#0d1424",
        "bg_card": "#111a2e",
        "bg_pane": "#0e1628",
        "bg_input": "#090e1a",
        "bg_input_focus": "#0b1222",
        "bg_table": "#090e1a",
        "bg_table_alt": "#0d1424",
        "bg_table_sel": "#172b4d",
        "bg_button": "#172238",
        "bg_button_hover": "#1f2e4a",
        "bg_button_pressed": "#121b2d",
        "bg_button_disabled": "#0f1626",
        "bg_icon_btn": "#131d33",
        "bg_chip": "#111a2e",
        "border_subtle": "#1e293b",
        "border_card": "#1e2b45",
        "border_input": "#23314d",
        "border_input_hover": "#33476e",
        "border_btn": "#283854",
        "border_btn_hover": "#3b4f75",
        "border_btn_disabled": "#1a2438",
        "border_row": "#131d33",
        "text_primary": "#e2e8f0",
        "text_bright": "#f8fafc",
        "text_secondary": "#94a3b8",
        "text_muted": "#64748b",
        "text_disabled": "#475569",
        "text_accent": "#38bdf8",
        "text_detail": "#cbd5e1",
        "scrollbar": "#23314d",
        "scrollbar_hover": "#33476e",
        "banner_detail": "#cbd5e1",
        "key_warning": "#facc15",
        "key_ok": "#4ade80",
        "key_missing": "#64748b",
        "log_colors": {
            "timestamp": "#64748b",
            "INFO": ("#60a5fa", False),
            "WARNING": ("#facc15", True),
            "ERROR": ("#fb923c", True),
            "CRITICAL": ("#f87171", True),
        },
        "category_styles": {
            "Modified": ("#fca5a5", "#3f151d"),
            "Added": ("#7dd3fc", "#0c2d42"),
            "Deleted": ("#fdba74", "#40200b"),
            "Renamed": ("#c4b5fd", "#291c4e"),
            "Metadata": ("#fde047", "#382c09"),
            "Unreadable": ("#cbd5e1", "#1e293b"),
        },
        "banner_styles": {
            "neutral": ("#94a3b8", "#111827", "#1e293b", "#475569"),
            "clean": ("#4ade80", "#0b2217", "#14532d", "#22c55e"),
            "warning": ("#facc15", "#271e07", "#713f12", "#eab308"),
            "alert": ("#f87171", "#2c0f14", "#7f1d1d", "#ef4444"),
            "error": ("#fb923c", "#2d1609", "#7c2d12", "#f97316"),
        },
    },
    "light": {
        "bg_window": "#f1f5f9",
        "bg_topbar": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ffffff, stop:0.5 #f8fafc, stop:1 #ffffff)",
        "bg_sidebar": "#f8fafc",
        "bg_card": "#ffffff",
        "bg_pane": "#ffffff",
        "bg_input": "#ffffff",
        "bg_input_focus": "#ffffff",
        "bg_table": "#ffffff",
        "bg_table_alt": "#f8fafc",
        "bg_table_sel": "#dbeafe",
        "bg_button": "#ffffff",
        "bg_button_hover": "#f1f5f9",
        "bg_button_pressed": "#e2e8f0",
        "bg_button_disabled": "#f8fafc",
        "bg_icon_btn": "#f1f5f9",
        "bg_chip": "#f1f5f9",
        "border_subtle": "#e2e8f0",
        "border_card": "#cbd5e1",
        "border_input": "#cbd5e1",
        "border_input_hover": "#94a3b8",
        "border_btn": "#cbd5e1",
        "border_btn_hover": "#94a3b8",
        "border_btn_disabled": "#e2e8f0",
        "border_row": "#f1f5f9",
        "text_primary": "#0f172a",
        "text_bright": "#020617",
        "text_secondary": "#475569",
        "text_muted": "#64748b",
        "text_disabled": "#94a3b8",
        "text_accent": "#0284c7",
        "text_detail": "#334155",
        "scrollbar": "#cbd5e1",
        "scrollbar_hover": "#94a3b8",
        "banner_detail": "#334155",
        "key_warning": "#b45309",
        "key_ok": "#15803d",
        "key_missing": "#64748b",
        "log_colors": {
            "timestamp": "#64748b",
            "INFO": ("#1d4ed8", False),
            "WARNING": ("#b45309", True),
            "ERROR": ("#c2410c", True),
            "CRITICAL": ("#b91c1c", True),
        },
        "category_styles": {
            "Modified": ("#b91c1c", "#fee2e2"),
            "Added": ("#0369a1", "#e0f2fe"),
            "Deleted": ("#c2410c", "#ffedd5"),
            "Renamed": ("#6d28d9", "#ede9fe"),
            "Metadata": ("#a16207", "#fef9c3"),
            "Unreadable": ("#334155", "#e2e8f0"),
        },
        "banner_styles": {
            "neutral": ("#334155", "#f8fafc", "#cbd5e1", "#64748b"),
            "clean": ("#15803d", "#f0fdf4", "#bbf7d0", "#16a34a"),
            "warning": ("#a16207", "#fefce8", "#fde68a", "#eab308"),
            "alert": ("#b91c1c", "#fef2f2", "#fecaca", "#dc2626"),
            "error": ("#c2410c", "#fff7ed", "#fed7aa", "#ea580c"),
        },
    },
}


def get_theme(theme_name="dark"):
    """Return the palette dictionary for 'dark' or 'light'."""
    if theme_name not in THEME_DATA:
        raise ValueError(f"Unknown theme: {theme_name!r}")
    return THEME_DATA[theme_name]


def build_stylesheet(theme_name="dark"):
    """Build the full Qt stylesheet for the requested theme ('dark' or 'light')."""
    t = get_theme(theme_name)
    return f"""
QMainWindow, QDialog {{
    background-color: {t["bg_window"]};
    color: {t["text_primary"]};
    font-family: "Inter", "Segoe UI", "Ubuntu", "Noto Sans", sans-serif;
    font-size: 14px;
}}

QWidget {{
    color: {t["text_primary"]};
}}

/* Top Navigation / Brand Bar */
QFrame#topBar {{
    background: {t["bg_topbar"]};
    border-bottom: 1px solid {t["border_subtle"]};
}}

QLabel#appTitle {{
    color: {t["text_bright"]};
    background: transparent;
}}

QLabel#appSubtitle {{
    color: {t["text_accent"]};
    background: transparent;
}}

QLabel#dialogTitle {{
    font-size: 18px;
    font-weight: 700;
    color: {t["text_bright"]};
}}

QLabel#dialogSubtitle {{
    font-size: 13px;
    color: {t["text_secondary"]};
}}

/* Left Sidebar */
QFrame#sidebar, QScrollArea#sidebarScroll, QWidget#sidebarInner {{
    background-color: {t["bg_sidebar"]};
}}

QFrame#sidebar {{
    border-right: 1px solid {t["border_subtle"]};
}}

QFrame#card {{
    background-color: {t["bg_card"]};
    border: 1px solid {t["border_card"]};
    border-radius: 10px;
}}

QLabel#sectionHeader {{
    color: {t["text_bright"]};
    font-size: 14px;
    font-weight: 800;
    letter-spacing: 0.8px;
    padding: 0px;
    margin: 0px;
    border: none;
}}

QFrame#sectionDivider {{
    background-color: {t["border_card"]};
    border: none;
    min-height: 1px;
    max-height: 1px;
}}

QLabel#fieldLabel {{
    color: {t["text_bright"]};
    font-size: 14px;
    font-weight: 700;
    padding: 0px;
    margin: 0px;
    border: none;
}}

QLabel#kpiValue {{
    color: {t["text_detail"]};
    font-size: 18px;
    font-weight: 700;
}}

QLabel#monoValue {{
    color: {t["text_detail"]};
    font-family: "JetBrains Mono", "Fira Code", "DejaVu Sans Mono", monospace;
    font-size: 13px;
}}

/* Inputs */
QLineEdit, QPlainTextEdit, QListWidget, QComboBox {{
    background-color: {t["bg_input"]};
    border: 1px solid {t["border_input"]};
    border-radius: 8px;
    padding: 9px 12px;
    font-size: 14px;
    color: {t["text_bright"]};
    selection-background-color: #2563eb;
    selection-color: #ffffff;
}}

QLineEdit:hover, QComboBox:hover {{
    border-color: {t["border_input_hover"]};
}}

QLineEdit:focus, QPlainTextEdit:focus, QListWidget:focus, QComboBox:focus {{
    border: 1px solid #3b82f6;
    background-color: {t["bg_input_focus"]};
}}

QComboBox::drop-down {{
    border: none;
    width: 24px;
}}

QComboBox QAbstractItemView {{
    background-color: {t["bg_card"]};
    border: 1px solid {t["border_card"]};
    selection-background-color: #2563eb;
    selection-color: #ffffff;
    color: {t["text_primary"]};
}}

/* Buttons */
QPushButton {{
    background-color: {t["bg_button"]};
    border: 1px solid {t["border_btn"]};
    border-radius: 8px;
    padding: 7px 14px;
    color: {t["text_primary"]};
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: {t["bg_button_hover"]};
    border-color: {t["border_btn_hover"]};
    color: {t["text_bright"]};
}}

QPushButton:pressed {{
    background-color: {t["bg_button_pressed"]};
}}

QPushButton:disabled {{
    background-color: {t["bg_button_disabled"]};
    border-color: {t["border_btn_disabled"]};
    color: {t["text_disabled"]};
}}

QPushButton#iconButton {{
    padding: 7px 12px;
    font-size: 13px;
    background-color: {t["bg_icon_btn"]};
}}

QPushButton#linkButton {{
    background: transparent;
    border: none;
    padding: 0px;
    margin: 0px;
    color: {t["text_accent"]};
    font-size: 13px;
    font-weight: 600;
    text-align: left;
}}

QPushButton#linkButton:hover {{
    background: transparent;
    border: none;
    color: {t["text_bright"]};
    text-decoration: underline;
}}

QPushButton#themeButton, QPushButton#browseButton {{
    padding: 0px;
    background-color: {t["bg_icon_btn"]};
    border-radius: 8px;
}}

QPushButton#primaryButton {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2563eb, stop:1 #1d4ed8);
    border: 1px solid #3b82f6;
    color: #ffffff;
    padding: 9px 18px;
}}

QPushButton#primaryButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3b82f6, stop:1 #2563eb);
    border-color: #60a5fa;
}}

QPushButton#primaryButton:disabled {{
    background: {t["bg_button_disabled"]};
    border-color: {t["border_btn_disabled"]};
    color: {t["text_disabled"]};
}}

QPushButton#initButton {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #16a34a, stop:1 #15803d);
    border: 1px solid #22c55e;
    color: #ffffff;
    padding: 9px 18px;
}}

QPushButton#initButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22c55e, stop:1 #16a34a);
    border-color: #4ade80;
    color: #ffffff;
}}

QPushButton#initButton:disabled {{
    background: {t["bg_button_disabled"]};
    border-color: {t["border_btn_disabled"]};
    color: {t["text_disabled"]};
}}

QPushButton#updateButton {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #eab308, stop:1 #ca8a04);
    border: 1px solid #facc15;
    color: #0f172a;
    padding: 9px 18px;
}}

QPushButton#updateButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #facc15, stop:1 #eab308);
    border-color: #fde047;
    color: #0f172a;
}}

QPushButton#updateButton:disabled {{
    background: {t["bg_button_disabled"]};
    border-color: {t["border_btn_disabled"]};
    color: {t["text_disabled"]};
}}

/* Filter Chips */
QPushButton[filterChip="true"] {{
    background-color: {t["bg_chip"]};
    border: 1px solid {t["border_card"]};
    border-radius: 16px;
    padding: 6px 14px;
    font-size: 13px;
    font-weight: 600;
    color: {t["text_secondary"]};
}}

QPushButton[filterChip="true"]:hover {{
    border-color: {t["border_btn_hover"]};
    color: {t["text_bright"]};
}}

QPushButton[filterChip="true"]:checked {{
    background-color: #2563eb;
    border-color: #3b82f6;
    color: #ffffff;
}}

/* Tabs */
QTabWidget::pane {{
    border: 1px solid {t["border_card"]};
    border-radius: 10px;
    background-color: {t["bg_pane"]};
    top: -1px;
}}

QTabBar::tab {{
    background-color: transparent;
    border: 1px solid transparent;
    border-bottom: 2px solid transparent;
    padding: 11px 22px;
    margin-right: 8px;
    color: {t["text_muted"]};
    font-weight: 700;
    font-size: 14px;
}}

QTabBar::tab:hover {{
    color: {t["text_primary"]};
}}

QTabBar::tab:selected {{
    color: {t["text_bright"]};
    border-bottom: 2px solid #2563eb;
}}

/* Table */
QTableWidget {{
    background-color: {t["bg_table"]};
    alternate-background-color: {t["bg_table_alt"]};
    border: 1px solid {t["border_card"]};
    border-radius: 8px;
    gridline-color: transparent;
    selection-background-color: {t["bg_table_sel"]};
    selection-color: {t["text_bright"]};
    font-size: 14px;
    outline: 0;
}}

QTableWidget::item {{
    padding: 9px 14px;
    border-bottom: 1px solid {t["border_row"]};
}}

QHeaderView::section {{
    background-color: {t["bg_card"]};
    color: {t["text_secondary"]};
    border: none;
    border-bottom: 1px solid {t["border_card"]};
    padding: 11px 14px;
    font-size: 12px;
    font-weight: 700;
    text-transform: uppercase;
}}

/* Progress Bar */
QProgressBar {{
    background-color: {t["bg_window"]};
    border: none;
    height: 3px;
}}

QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3b82f6, stop:1 #38bdf8);
}}

/* Scrollbars */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: {t["scrollbar"]};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::handle:vertical:hover {{
    background: {t["scrollbar_hover"]};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}

QScrollBar::handle:horizontal {{
    background: {t["scrollbar"]};
    border-radius: 4px;
    min-width: 24px;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}
"""


CATEGORY_STYLES = THEME_DATA["dark"]["category_styles"]
BANNER_STYLES = THEME_DATA["dark"]["banner_styles"]
APP_STYLESHEET = build_stylesheet("dark")
