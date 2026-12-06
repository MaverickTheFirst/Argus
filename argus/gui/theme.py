"""Dark and light visual themes, QSS stylesheet builder, and semantic status colors."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

THEME_DATA = {
    "dark": {
        "bg_window": "#121214",
        "bg_topbar": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #161618, stop:0.5 #1d1d21, stop:1 #161618)",
        "bg_sidebar": "#161619",
        "bg_card": "#1e1e22",
        "bg_pane": "#19191d",
        "bg_input": "#121215",
        "bg_input_focus": "#17171b",
        "bg_table": "#121215",
        "bg_table_alt": "#18181c",
        "bg_table_sel": "#2c2c34",
        "bg_button": "#26262b",
        "bg_button_hover": "#323238",
        "bg_button_pressed": "#1e1e22",
        "bg_button_disabled": "#18181c",
        "bg_icon_btn": "#242429",
        "bg_chip": "#1e1e22",
        "border_subtle": "#2a2a30",
        "border_card": "#2f2f36",
        "border_input": "#35353d",
        "border_input_hover": "#4b4b56",
        "border_btn": "#3a3a44",
        "border_btn_hover": "#52525e",
        "border_btn_disabled": "#242429",
        "border_row": "#222227",
        "text_primary": "#e4e4e7",
        "text_bright": "#fafafa",
        "text_secondary": "#a1a1aa",
        "text_muted": "#71717a",
        "text_disabled": "#52525b",
        "text_accent": "#38bdf8",
        "text_detail": "#d4d4d8",
        "scrollbar": "#34343c",
        "scrollbar_hover": "#4e4e5a",
        "banner_detail": "#d4d4d8",
        "key_warning": "#facc15",
        "key_ok": "#4ade80",
        "key_missing": "#71717a",
        "header_buttons": {
            "init": ("#132a1d", "#163524", "#183d29", "#1d4a32", "#22c55e", "#4ade80", "#dcfce7"),
            "update": ("#2b240d", "#342b0f", "#3b3111", "#473b15", "#eab308", "#facc15", "#fef9c3"),
            "check": ("#162542", "#1a2d52", "#1e3561", "#244075", "#3b82f6", "#60a5fa", "#dbeafe"),
        },
        "log_colors": {
            "timestamp": "#71717a",
            "INFO": ("#60a5fa", False),
            "WARNING": ("#facc15", True),
            "ERROR": ("#fb923c", True),
            "CRITICAL": ("#f87171", True),
        },
        "category_styles": {
            "Modified": ("#fca5a5", "#3b171d"),
            "Added": ("#7dd3fc", "#102c3d"),
            "Deleted": ("#fdba74", "#3c1f0d"),
            "Renamed": ("#c4b5fd", "#291e47"),
            "Metadata": ("#fde047", "#362b0b"),
            "Unreadable": ("#d4d4d8", "#27272a"),
        },
        "banner_styles": {
            "neutral": ("#a1a1aa", "#1b1b1f", "#2f2f36", "#71717a"),
            "clean": ("#4ade80", "#112419", "#166534", "#22c55e"),
            "warning": ("#facc15", "#27200c", "#854d0e", "#eab308"),
            "alert": ("#f87171", "#2c1317", "#991b1b", "#ef4444"),
            "error": ("#fb923c", "#2d190e", "#9a3412", "#f97316"),
        },
    },
    "light": {
        "bg_window": "#f4f4f5",
        "bg_topbar": "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #ffffff, stop:0.5 #fafafa, stop:1 #ffffff)",
        "bg_sidebar": "#fafafa",
        "bg_card": "#ffffff",
        "bg_pane": "#ffffff",
        "bg_input": "#ffffff",
        "bg_input_focus": "#ffffff",
        "bg_table": "#ffffff",
        "bg_table_alt": "#fafafa",
        "bg_table_sel": "#dbeafe",
        "bg_button": "#ffffff",
        "bg_button_hover": "#f4f4f5",
        "bg_button_pressed": "#e4e4e7",
        "bg_button_disabled": "#f4f4f5",
        "bg_icon_btn": "#f4f4f5",
        "bg_chip": "#f4f4f5",
        "border_subtle": "#e4e4e7",
        "border_card": "#d4d4d8",
        "border_input": "#d4d4d8",
        "border_input_hover": "#a1a1aa",
        "border_btn": "#d4d4d8",
        "border_btn_hover": "#a1a1aa",
        "border_btn_disabled": "#e4e4e7",
        "border_row": "#f4f4f5",
        "text_primary": "#18181b",
        "text_bright": "#09090b",
        "text_secondary": "#52525b",
        "text_muted": "#71717a",
        "text_disabled": "#a1a1aa",
        "text_accent": "#0284c7",
        "text_detail": "#3f3f46",
        "scrollbar": "#d4d4d8",
        "scrollbar_hover": "#a1a1aa",
        "banner_detail": "#3f3f46",
        "key_warning": "#b45309",
        "key_ok": "#15803d",
        "key_missing": "#71717a",
        "header_buttons": {
            "init": ("#dcfce7", "#bbf7d0", "#bbf7d0", "#86efac", "#4ade80", "#22c55e", "#166534"),
            "update": ("#fef9c3", "#fef08a", "#fef08a", "#fde047", "#facc15", "#eab308", "#854d0e"),
            "check": ("#dbeafe", "#bfdbfe", "#bfdbfe", "#93c5fd", "#60a5fa", "#3b82f6", "#1e40af"),
        },
        "log_colors": {
            "timestamp": "#71717a",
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
            "Unreadable": ("#3f3f46", "#e4e4e7"),
        },
        "banner_styles": {
            "neutral": ("#3f3f46", "#fafafa", "#d4d4d8", "#71717a"),
            "clean": ("#15803d", "#f0fdf4", "#bbf7d0", "#16a34a"),
            "warning": ("#a16207", "#fefce8", "#fde68a", "#eab308"),
            "alert": ("#b91c1c", "#fef2f2", "#fecaca", "#dc2626"),
            "error": ("#c2410c", "#fff7ed", "#fed7aa", "#ea580c"),
        },
    },
}


def detect_system_theme():
    """Detect whether the host desktop environment prefers 'dark' or 'light' mode."""
    app = QApplication.instance()
    gui_app = QGuiApplication.instance()
    if gui_app is not None:
        scheme = gui_app.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return "dark"
        if scheme == Qt.ColorScheme.Light:
            return "light"
    if app is not None:
        window_color = app.style().standardPalette().color(QPalette.Window)
        return "dark" if window_color.lightness() < 128 else "light"
    return "dark"


def resolve_theme_name(theme_name="dark"):
    """Resolve 'dark', 'light', or 'system' to a concrete THEME_DATA key."""
    if theme_name == "system":
        return detect_system_theme()
    if theme_name not in THEME_DATA:
        raise ValueError(f"Unknown theme: {theme_name!r}")
    return theme_name


def get_theme(theme_name="dark"):
    """Return the palette dictionary for 'dark', 'light', or 'system'."""
    return THEME_DATA[resolve_theme_name(theme_name)]


def build_stylesheet(theme_name="dark"):
    """Build the full Qt stylesheet for 'dark', 'light', or 'system'."""
    resolved = resolve_theme_name(theme_name)
    t = THEME_DATA[resolved]
    hb_init = t["header_buttons"]["init"]
    hb_update = t["header_buttons"]["update"]
    hb_check = t["header_buttons"]["check"]
    menu_checked_bg = t["bg_button_hover"] if resolved == "light" else t["bg_button"]
    menu_selected_bg = t["bg_button_pressed"] if resolved == "light" else t["bg_button_hover"]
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

QWidget#headerGroup {{
    background: transparent;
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
    font-weight: 400;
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

QPushButton#themeButton {{
    padding: 7px 21px 7px 10px;
    background-color: {t["bg_icon_btn"]};
    border: 1px solid {t["border_btn"]};
    border-radius: 7px;
    color: {t["text_primary"]};
    font-size: 13px;
    font-weight: 600;
}}

QPushButton#themeButton:hover, QPushButton#themeButton:open {{
    background-color: {t["bg_button_hover"]};
    border-color: {t["border_btn_hover"]};
    color: {t["text_bright"]};
}}

QPushButton#themeButton::menu-indicator {{
    subcontrol-origin: padding;
    subcontrol-position: right center;
    right: 8px;
    width: 10px;
}}

QFrame#headerDivider {{
    background-color: {t["border_card"]};
    border: none;
    min-width: 1px;
    max-width: 1px;
}}

QMenu {{
    background-color: {t["bg_card"]};
    border: 1px solid {t["border_btn"]};
    border-radius: 10px;
    padding: 6px;
    color: {t["text_primary"]};
}}

QMenu::item {{
    padding: 8px 16px;
    margin: 2px 0px;
    border-radius: 7px;
    font-weight: 600;
}}

QMenu::item:selected {{
    background-color: {menu_selected_bg};
    color: {t["text_bright"]};
}}

QMenu#themeMenu {{
    background-color: {t["bg_card"]};
    border: 1px solid {t["border_btn"]};
    border-radius: 10px;
    padding: 6px;
    color: {t["text_primary"]};
}}

QMenu#themeMenu::item {{
    padding: 9px 12px 9px 22px;
    margin: 2px 0px;
    border-radius: 7px;
    font-weight: 600;
    font-size: 13px;
    background-color: transparent;
}}

QMenu#themeMenu::icon {{
    position: absolute;
    left: 14px;
}}

QMenu#themeMenu::indicator {{
    width: 0px;
    height: 0px;
}}

QMenu#themeMenu::item:checked {{
    background-color: {menu_checked_bg};
    color: {t["text_accent"]};
}}

QMenu#themeMenu::item:selected {{
    background-color: {menu_selected_bg};
    color: {t["text_bright"]};
}}

QMenu#themeMenu::item:checked:selected {{
    background-color: {menu_selected_bg};
    color: {t["text_accent"]};
}}

QPushButton#browseButton {{
    padding: 0px;
    background-color: {t["bg_icon_btn"]};
    border-radius: 8px;
}}

QPushButton#primaryButton {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {hb_check[0]}, stop:1 {hb_check[1]});
    border: 1px solid {hb_check[4]};
    border-radius: 7px;
    color: {hb_check[6]};
    font-size: 13px;
    padding: 7px 11px;
}}

QPushButton#primaryButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {hb_check[2]}, stop:1 {hb_check[3]});
    border-color: {hb_check[5]};
    color: {hb_check[6]};
}}

QPushButton#primaryButton:disabled {{
    background: {t["bg_button_disabled"]};
    border-color: {t["border_btn_disabled"]};
    color: {t["text_disabled"]};
}}

QPushButton#initButton {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {hb_init[0]}, stop:1 {hb_init[1]});
    border: 1px solid {hb_init[4]};
    border-radius: 7px;
    color: {hb_init[6]};
    font-size: 13px;
    padding: 7px 11px;
}}

QPushButton#initButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {hb_init[2]}, stop:1 {hb_init[3]});
    border-color: {hb_init[5]};
    color: {hb_init[6]};
}}

QPushButton#initButton:disabled {{
    background: {t["bg_button_disabled"]};
    border-color: {t["border_btn_disabled"]};
    color: {t["text_disabled"]};
}}

QPushButton#updateButton {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {hb_update[0]}, stop:1 {hb_update[1]});
    border: 1px solid {hb_update[4]};
    border-radius: 7px;
    color: {hb_update[6]};
    font-size: 13px;
    padding: 7px 11px;
}}

QPushButton#updateButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {hb_update[2]}, stop:1 {hb_update[3]});
    border-color: {hb_update[5]};
    color: {hb_update[6]};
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
