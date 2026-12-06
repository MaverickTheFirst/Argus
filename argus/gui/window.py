"""Modern desktop main window for Argus file integrity monitoring."""

import os
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRect, QSettings, QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QFont, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..exceptions import ArgusError, RootMissingError, TamperError
from ..formatting import safe
from ..keys import key_permission_warning
from ..operations import accept_changes, compare_to_baseline, create_baseline, open_baseline
from ..reporting import log
from .audit import audit_session, log_changes, log_outcome
from .branding import (
    create_argus_icon,
    create_argus_logo_widget,
    create_check_icon,
    create_folder_icon,
    create_moon_icon,
    create_plus_icon,
    create_sun_icon,
    create_system_icon,
    create_update_icon,
)
from .changes_view import ChangesWidget
from .dialogs import InitBaselineDialog
from .log_view import LogViewerWidget
from .theme import build_stylesheet, get_theme, resolve_theme_name
from .workers import TaskWorker


class _TopBarLayout(QLayout):
    """Single-row split header layout that wraps controls onto a second row when narrow."""

    def __init__(self, parent=None, hspacing=16, vspacing=12):
        super().__init__(parent)
        self._hspacing = hspacing
        self._vspacing = vspacing
        self._items = []

    def __del__(self):
        while self.takeAt(0) is not None:
            pass

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        return Qt.Orientations()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self):
        left_m, top_m, right_m, bottom_m = self.getContentsMargins()
        if len(self._items) < 2:
            return QSize(left_m + right_m, top_m + bottom_m)
        brand = self._items[0].sizeHint()
        controls = self._items[1].sizeHint()
        return QSize(
            left_m + brand.width() + self._hspacing + controls.width() + right_m,
            top_m + max(brand.height(), controls.height()) + bottom_m,
        )

    def minimumSize(self):
        left_m, top_m, right_m, bottom_m = self.getContentsMargins()
        min_w = 0
        min_h = 0
        for item in self._items:
            sz = item.minimumSize()
            min_w = max(min_w, sz.width())
            min_h = max(min_h, sz.height())
        return QSize(left_m + min_w + right_m, top_m + min_h + bottom_m)

    def _do_layout(self, rect, test_only):
        left_m, top_m, right_m, bottom_m = self.getContentsMargins()
        effective = rect.adjusted(left_m, top_m, -right_m, -bottom_m)
        if len(self._items) < 2:
            return top_m + bottom_m

        brand_item, controls_item = self._items[0], self._items[1]
        brand_sz = brand_item.sizeHint()
        controls_sz = controls_item.sizeHint()

        if effective.width() >= brand_sz.width() + self._hspacing + controls_sz.width():
            row_h = max(brand_sz.height(), controls_sz.height())
            if not test_only:
                brand_y = effective.y() + (row_h - brand_sz.height()) // 2
                controls_y = effective.y() + (row_h - controls_sz.height()) // 2
                controls_x = effective.right() - controls_sz.width() + 1
                brand_item.setGeometry(QRect(QPoint(effective.x(), brand_y), brand_sz))
                controls_item.setGeometry(QRect(QPoint(controls_x, controls_y), controls_sz))
            return top_m + row_h + bottom_m

        if not test_only:
            brand_item.setGeometry(QRect(QPoint(effective.x(), effective.y()), brand_sz))
            controls_x = max(effective.x(), effective.right() - controls_sz.width() + 1)
            controls_y = effective.y() + brand_sz.height() + self._vspacing
            controls_item.setGeometry(QRect(QPoint(controls_x, controls_y), controls_sz))
        return top_m + brand_sz.height() + self._vspacing + controls_sz.height() + bottom_m


class ArgusMainWindow(QMainWindow):
    """Primary desktop window coordinating baseline setup, integrity checks, updates, and logs."""

    def __init__(self, baseline_path="baseline.json", key_path="argus.key", log_path="argus.log",
                 theme="dark", settings=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ARGUS — File Integrity Checker")
        self.setWindowIcon(create_argus_icon())
        self.resize(1240, 760)
        self.setMinimumSize(900, 580)

        self._worker = None
        self._theme_mode = theme
        self._theme_name = resolve_theme_name(theme)
        self._active_excludes = []
        self._exclusions_expanded = False
        self._settings = settings if settings is not None else QSettings("Argus", "Argus")
        self._restoring_state = False

        central = QWidget()
        self.setCentralWidget(central)
        shell_layout = QVBoxLayout(central)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        shell_layout.addWidget(self._build_top_bar())

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3)
        self.progress.setVisible(False)
        shell_layout.addWidget(self.progress)

        workspace = QWidget()
        workspace_layout = QHBoxLayout(workspace)
        workspace_layout.setContentsMargins(0, 0, 0, 0)
        workspace_layout.setSpacing(0)

        workspace_layout.addWidget(self._build_sidebar(baseline_path, key_path, log_path))

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 22, 24, 22)
        content_layout.setSpacing(0)

        self.tabs = QTabWidget()
        self.changes_view = ChangesWidget(theme=self._theme_name)
        self.log_view = LogViewerWidget(log_path)
        self.tabs.addTab(self.changes_view, "Integrity Check")
        self.tabs.addTab(self.log_view, "Audit Log")
        content_layout.addWidget(self.tabs, 1)

        workspace_layout.addWidget(content, 1)
        shell_layout.addWidget(workspace, 1)

        self._fullscreen_shortcut = QShortcut(QKeySequence(Qt.Key_F11), self)
        self._fullscreen_shortcut.activated.connect(self.toggle_fullscreen)

        self.set_theme(self._theme_mode)
        app = QApplication.instance()
        if app is not None:
            app.setEffectEnabled(Qt.UI_FadeMenu, False)
            app.setEffectEnabled(Qt.UI_AnimateMenu, False)
        self._system_hints = QGuiApplication.styleHints() if QGuiApplication.instance() is not None else None
        if self._system_hints is not None:
            self._system_hints.colorSchemeChanged.connect(self._on_system_color_scheme_changed)
        self.inspect_baseline()
        self._restore_window_state()

    def _build_top_bar(self):
        bar = QFrame()
        bar.setObjectName("topBar")
        layout = _TopBarLayout(bar, hspacing=16, vspacing=12)
        layout.setContentsMargins(24, 16, 24, 16)

        brand_widget = QWidget(bar)
        brand_widget.setObjectName("headerGroup")
        brand_row = QHBoxLayout(brand_widget)
        brand_row.setContentsMargins(0, 0, 0, 0)
        brand_row.setSpacing(16)

        logo_widget = create_argus_logo_widget(48, parent=brand_widget)
        brand_row.addWidget(logo_widget)

        brand_col = QVBoxLayout()
        brand_col.setContentsMargins(0, 0, 0, 0)
        brand_col.setSpacing(2)

        self.app_title = QLabel("ARGUS")
        self.app_title.setObjectName("appTitle")
        title_font = QFont("Montserrat", 25)
        title_font.setStyleHint(QFont.SansSerif)
        title_font.setWeight(QFont.Weight.Black)
        title_font.setLetterSpacing(QFont.AbsoluteSpacing, 8)
        self.app_title.setFont(title_font)

        self.app_subtitle = QLabel("FILE INTEGRITY MONITORING SYSTEM")
        self.app_subtitle.setObjectName("appSubtitle")
        sub_font = QFont("Montserrat", 11)
        sub_font.setStyleHint(QFont.SansSerif)
        sub_font.setWeight(QFont.Weight.Bold)
        sub_font.setLetterSpacing(QFont.AbsoluteSpacing, 2.5)
        self.app_subtitle.setFont(sub_font)

        brand_col.addWidget(self.app_title)
        brand_col.addWidget(self.app_subtitle)
        brand_row.addLayout(brand_col)
        brand_widget.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        layout.addWidget(brand_widget)

        controls_widget = QWidget(bar)
        controls_widget.setObjectName("headerGroup")
        right_controls = QHBoxLayout(controls_widget)
        right_controls.setContentsMargins(0, 0, 0, 0)
        right_controls.setSpacing(10)

        self.init_btn = QPushButton("New Baseline")
        self.init_btn.setObjectName("initButton")
        self.init_btn.setIconSize(QSize(21, 15))
        self.init_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.init_btn.setCursor(Qt.PointingHandCursor)
        self.init_btn.clicked.connect(self.open_init_dialog)

        self.update_btn = QPushButton("Update Baseline")
        self.update_btn.setObjectName("updateButton")
        self.update_btn.setIconSize(QSize(21, 15))
        self.update_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.update_btn.setCursor(Qt.PointingHandCursor)
        self.update_btn.clicked.connect(lambda: self.start_update(skip_confirm=False))

        self.check_btn = QPushButton("Check Integrity")
        self.check_btn.setObjectName("primaryButton")
        self.check_btn.setIconSize(QSize(21, 15))
        self.check_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.check_btn.setCursor(Qt.PointingHandCursor)
        self.check_btn.clicked.connect(self.start_check)

        actions_layout = QHBoxLayout()
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(6)
        actions_layout.addWidget(self.init_btn)
        actions_layout.addWidget(self.update_btn)
        actions_layout.addWidget(self.check_btn)

        self.header_divider = QFrame()
        self.header_divider.setObjectName("headerDivider")
        self.header_divider.setFixedSize(1, 22)

        self.theme_btn = QPushButton("Dark")
        self.theme_btn.setObjectName("themeButton")
        self.theme_btn.setIconSize(QSize(20, 15))
        self.theme_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.setToolTip("Select color theme")

        self.theme_menu = QMenu(self.theme_btn)
        self.theme_menu.setObjectName("themeMenu")
        self.theme_menu.setWindowFlag(Qt.FramelessWindowHint, True)
        self.theme_menu.setWindowFlag(Qt.NoDropShadowWindowHint, True)
        self.theme_menu.setAttribute(Qt.WA_TranslucentBackground, True)
        theme_group = QActionGroup(self.theme_menu)
        theme_group.setExclusive(True)

        self.light_theme_action = QAction("Light", self.theme_menu)
        self.light_theme_action.setCheckable(True)
        self.light_theme_action.triggered.connect(lambda: self.set_theme("light"))

        self.dark_theme_action = QAction("Dark", self.theme_menu)
        self.dark_theme_action.setCheckable(True)
        self.dark_theme_action.triggered.connect(lambda: self.set_theme("dark"))

        self.system_theme_action = QAction("System Default", self.theme_menu)
        self.system_theme_action.setCheckable(True)
        self.system_theme_action.triggered.connect(lambda: self.set_theme("system"))

        theme_group.addAction(self.light_theme_action)
        theme_group.addAction(self.dark_theme_action)
        theme_group.addAction(self.system_theme_action)
        self.theme_menu.addAction(self.light_theme_action)
        self.theme_menu.addAction(self.dark_theme_action)
        self.theme_menu.addAction(self.system_theme_action)
        self.theme_btn.setMenu(self.theme_menu)

        right_controls.addLayout(actions_layout)
        right_controls.addWidget(self.header_divider, 0, Qt.AlignVCenter)
        right_controls.addWidget(self.theme_btn)
        controls_widget.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        layout.addWidget(controls_widget)
        return bar

    def _build_sidebar(self, baseline_path, key_path, log_path):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(340)

        outer = QVBoxLayout(sidebar)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setObjectName("sidebarScroll")
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        inner = QWidget()
        inner.setObjectName("sidebarInner")
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(22)

        layout.addWidget(self._build_info_card())
        layout.addWidget(self._build_config_card(baseline_path, key_path, log_path))
        layout.addStretch()

        scroll.setWidget(inner)
        outer.addWidget(scroll)
        return sidebar

    def _build_info_card(self):
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(18)

        layout.addLayout(self._section_header("BASELINE SUMMARY"))

        self.info_entries = QLabel("—")
        self.info_entries.setObjectName("kpiValue")
        layout.addLayout(self._summary_group("Tracked Entries", self.info_entries))

        self.info_root = QLabel("—")
        self.info_root.setObjectName("monoValue")
        self.info_root.setWordWrap(True)
        layout.addLayout(self._summary_group("Monitored Root", self.info_root))

        self.info_exclusions = QLabel("—")
        self.info_exclusions.setObjectName("monoValue")
        self.info_exclusions.setWordWrap(True)
        self.exclusions_toggle_btn = QPushButton()
        self.exclusions_toggle_btn.setObjectName("linkButton")
        self.exclusions_toggle_btn.setFlat(True)
        self.exclusions_toggle_btn.setCursor(Qt.PointingHandCursor)
        self.exclusions_toggle_btn.setVisible(False)
        self.exclusions_toggle_btn.clicked.connect(self._toggle_exclusions)
        excl_group = self._summary_group("Active Exclusions", self.info_exclusions)
        excl_group.addWidget(self.exclusions_toggle_btn, 0, Qt.AlignLeft)
        layout.addLayout(excl_group)

        self.info_key_warning = QLabel("No key file yet")
        self.info_key_warning.setWordWrap(True)
        layout.addLayout(self._summary_group("Key Security", self.info_key_warning))
        return card

    @staticmethod
    def _section_header(title):
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        header = QLabel(title)
        header.setObjectName("sectionHeader")
        header.setWordWrap(False)
        header.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        divider = QFrame()
        divider.setObjectName("sectionDivider")
        divider.setFixedHeight(1)
        box.addWidget(header)
        box.addWidget(divider)
        return box

    @staticmethod
    def _summary_group(title, value_widget):
        group = QVBoxLayout()
        group.setContentsMargins(0, 0, 0, 0)
        group.setSpacing(5)
        lbl = QLabel(title)
        lbl.setObjectName("fieldLabel")
        lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        group.addWidget(lbl)
        group.addWidget(value_widget)
        return group

    def _build_config_card(self, baseline_path, key_path, log_path):
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(16)

        layout.addLayout(self._section_header("WORKSPACE FILES"))

        self.baseline_edit = QLineEdit(baseline_path)
        self.baseline_edit.editingFinished.connect(self.inspect_baseline)
        self.base_browse_btn = self._make_browse_button("Browse baseline file", self._browse_baseline)
        layout.addLayout(self._labeled_path("Baseline", self.baseline_edit, self.base_browse_btn))

        self.key_edit = QLineEdit(key_path)
        self.key_edit.editingFinished.connect(self.inspect_baseline)
        self.key_browse_btn = self._make_browse_button("Browse HMAC key file", self._browse_key)
        layout.addLayout(self._labeled_path("HMAC Key", self.key_edit, self.key_browse_btn))

        self.log_edit = QLineEdit(log_path)
        self.log_edit.editingFinished.connect(lambda: self.log_view.set_log_path(self.log_path))
        self.log_browse_btn = self._make_browse_button("Browse audit log file", self._browse_log)
        layout.addLayout(self._labeled_path("Audit Log", self.log_edit, self.log_browse_btn))
        return card

    @staticmethod
    def _make_browse_button(tooltip, handler):
        btn = QPushButton()
        btn.setObjectName("browseButton")
        btn.setFixedSize(36, 36)
        btn.setIconSize(QSize(18, 18))
        btn.setCursor(Qt.PointingHandCursor)
        btn.setToolTip(tooltip)
        btn.setAccessibleName(tooltip)
        btn.clicked.connect(handler)
        return btn

    @staticmethod
    def _labeled_path(title, edit, button):
        col = QVBoxLayout()
        col.setSpacing(6)
        lbl = QLabel(title)
        lbl.setObjectName("fieldLabel")
        lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        col.addWidget(lbl)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(edit, 1)
        row.addWidget(button)
        col.addLayout(row)
        return col

    @property
    def baseline_path(self):
        return self.baseline_edit.text().strip()

    @property
    def key_path(self):
        return self.key_edit.text().strip()

    @property
    def log_path(self):
        return self.log_edit.text().strip()

    @property
    def theme_name(self):
        return self._theme_name

    @property
    def theme_mode(self):
        return self._theme_mode

    def _on_system_color_scheme_changed(self, _scheme=None):
        if self._theme_mode == "system":
            self.set_theme("system")

    def set_theme(self, theme_name):
        """Apply 'dark', 'light', or 'system' mode across the application and all child views."""
        resolved = resolve_theme_name(theme_name)
        stylesheet = build_stylesheet(resolved)
        self._theme_mode = theme_name
        self._theme_name = resolved
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(stylesheet)
        else:
            self.setStyleSheet(stylesheet)

        theme = get_theme(resolved)
        self.light_theme_action.setIcon(
            create_sun_icon(theme["text_accent"] if self._theme_mode == "light" else theme["text_primary"])
        )
        self.dark_theme_action.setIcon(
            create_moon_icon(theme["text_accent"] if self._theme_mode == "dark" else theme["text_primary"])
        )
        self.system_theme_action.setIcon(
            create_system_icon(theme["text_accent"] if self._theme_mode == "system" else theme["text_primary"])
        )
        self.light_theme_action.setChecked(self._theme_mode == "light")
        self.dark_theme_action.setChecked(self._theme_mode == "dark")
        self.system_theme_action.setChecked(self._theme_mode == "system")

        if self._theme_mode == "system":
            self.theme_btn.setText("System")
            self.theme_btn.setIcon(create_system_icon(theme["text_primary"], align_left=True))
            self.theme_btn.setToolTip(f"Select color theme (System Default: {resolved.title()})")
            self.theme_btn.setAccessibleName(f"Theme: System Default ({resolved.title()})")
        elif resolved == "dark":
            self.theme_btn.setText("Dark")
            self.theme_btn.setIcon(create_moon_icon(theme["text_primary"], align_left=True))
            self.theme_btn.setToolTip("Select color theme")
            self.theme_btn.setAccessibleName("Theme: Dark")
        else:
            self.theme_btn.setText("Light")
            self.theme_btn.setIcon(create_sun_icon(theme["text_primary"], align_left=True))
            self.theme_btn.setToolTip("Select color theme")
            self.theme_btn.setAccessibleName("Theme: Light")
        hb = theme["header_buttons"]
        self.init_btn.setIcon(create_plus_icon(hb["init"][6]))
        self.update_btn.setIcon(create_update_icon(hb["update"][6]))
        self.check_btn.setIcon(create_check_icon(hb["check"][6]))
        folder_icon = create_folder_icon(theme["text_primary"])
        for btn in (self.base_browse_btn, self.key_browse_btn, self.log_browse_btn):
            btn.setIcon(folder_icon)
        self.changes_view.set_theme(resolved)
        self.log_view.set_theme(resolved)
        self._refresh_key_warning()
        menu_style = self.theme_menu.style()
        menu_style.unpolish(self.theme_menu)
        menu_style.polish(self.theme_menu)
        self.theme_menu.update()

    def toggle_theme(self):
        """Toggle between dark and light GUI themes."""
        self.set_theme("light" if self._theme_name == "dark" else "dark")

    def _browse_baseline(self):
        chosen, _ = QFileDialog.getOpenFileName(self, "Select Baseline File", self.baseline_path, "JSON (*.json);;All Files (*)")
        if chosen:
            self.baseline_edit.setText(chosen)
            self.inspect_baseline()

    def _browse_key(self):
        chosen, _ = QFileDialog.getOpenFileName(self, "Select HMAC Key File", self.key_path, "Key Files (*.key);;All Files (*)")
        if chosen:
            self.key_edit.setText(chosen)
            self.inspect_baseline()

    def _browse_log(self):
        chosen, _ = QFileDialog.getSaveFileName(self, "Select Audit Log File", self.log_path, "Log Files (*.log);;All Files (*)")
        if chosen:
            self.log_edit.setText(chosen)
            self.log_view.set_log_path(chosen)

    def _refresh_key_warning(self):
        theme = get_theme(self._theme_name)
        warning = key_permission_warning(self.key_path) if self.key_path else None
        if warning:
            self.info_key_warning.setText(f"WARNING: {warning}")
            self.info_key_warning.setStyleSheet(f"color: {theme['key_warning']}; font-size: 13px; font-weight: 600;")
        elif os.path.exists(self.key_path):
            self.info_key_warning.setText("Protected (0600)")
            self.info_key_warning.setStyleSheet(f"color: {theme['key_ok']}; font-size: 13px; font-weight: 600;")
        else:
            self.info_key_warning.setText("No key file yet")
            self.info_key_warning.setStyleSheet(f"color: {theme['key_missing']}; font-size: 13px;")
        return warning

    def inspect_baseline(self):
        """Load and authenticate the configured baseline header (without scanning the filesystem)."""
        self._refresh_key_warning()
        if not self.baseline_path or not self.key_path:
            self._clear_info()
            return
        if not os.path.exists(self.baseline_path) or not os.path.exists(self.key_path):
            self._clear_info()
            self.changes_view.clear_results()
            self.changes_view.set_banner(
                "neutral",
                "No Baseline Loaded",
                "Initialize a new baseline or select an existing baseline and key file.",
            )
            return

        try:
            payload, _ = open_baseline(self.baseline_path, self.key_path)
        except TamperError as exc:
            self._clear_info()
            self.changes_view.clear_results()
            self.changes_view.set_banner("alert", "ALERT: Baseline Tamper Detected", str(exc))
            return
        except ArgusError as exc:
            self._clear_info()
            self.changes_view.clear_results()
            self.changes_view.set_banner("error", "Baseline Error", str(exc))
            return

        self._show_payload_info(payload)

    def _clear_info(self):
        self.info_root.setText("—")
        self.info_entries.setText("—")
        self._active_excludes = []
        self._exclusions_expanded = False
        self.info_exclusions.setText("—")
        self.info_exclusions.setToolTip("")
        self.exclusions_toggle_btn.setVisible(False)

    def _toggle_exclusions(self):
        self._exclusions_expanded = not self._exclusions_expanded
        self._render_exclusions()

    def _render_exclusions(self):
        excludes = self._active_excludes
        if not excludes:
            self.info_exclusions.setText("None")
            self.info_exclusions.setToolTip("")
            self.exclusions_toggle_btn.setVisible(False)
            return

        if len(excludes) <= 5:
            self.info_exclusions.setText(", ".join(safe(p) for p in excludes))
            self.info_exclusions.setToolTip("")
            self.exclusions_toggle_btn.setVisible(False)
            return

        all_text = ", ".join(safe(p) for p in excludes)
        if self._exclusions_expanded:
            self.info_exclusions.setText(all_text)
            self.info_exclusions.setToolTip("")
            self.exclusions_toggle_btn.setText("Show less")
        else:
            self.info_exclusions.setText(", ".join(safe(p) for p in excludes[:4]))
            self.info_exclusions.setToolTip(all_text)
            self.exclusions_toggle_btn.setText(f"+{len(excludes) - 4} more")
        self.exclusions_toggle_btn.setVisible(True)

    def _show_payload_info(self, payload):
        self.info_root.setText(safe(payload["root"]))
        self.info_entries.setText(str(len(payload["files"])))
        new_excludes = list(payload["exclude"])
        if new_excludes != self._active_excludes:
            self._exclusions_expanded = False
        self._active_excludes = new_excludes
        self._render_exclusions()

    def _set_busy(self, busy):
        for btn in (self.init_btn, self.check_btn, self.update_btn):
            btn.setEnabled(not busy)
        self.progress.setVisible(busy)

    def _run_worker(self, fn, on_success, on_failure):
        if self._worker is not None and self._worker.isRunning():
            return
        self._set_busy(True)
        worker = TaskWorker(fn, parent=self)
        self._worker = worker
        outcome = {}

        def on_succeeded(res):
            outcome["result"] = res

        def on_failed(exc):
            outcome["error"] = exc

        def on_finished():
            self._set_busy(False)
            if self._worker is worker:
                self._worker = None
            worker.deleteLater()
            if "error" in outcome:
                on_failure(outcome["error"])
            elif "result" in outcome:
                on_success(outcome["result"])

        worker.succeeded.connect(on_succeeded)
        worker.failed.connect(on_failed)
        worker.finished.connect(on_finished)
        worker.start()

    # ---------------------------------------------------------------- init

    def open_init_dialog(self):
        """Show the baseline initialization dialog and start initialization if confirmed."""
        dlg = InitBaselineDialog(self.baseline_path, self.key_path, parent=self)
        if dlg.exec():
            directory, baseline_path, key_path, excludes = dlg.values()
            self.baseline_edit.setText(baseline_path)
            self.key_edit.setText(key_path)
            self.start_init(directory, baseline_path, key_path, excludes, include_defaults=False)

    def start_init(self, directory, baseline_path, key_path, excludes=(), include_defaults=True):
        """Run baseline initialization in the background and update UI & audit log."""
        log_path = self.log_path

        def task():
            with audit_session(log_path) as log_err:
                if log_err:
                    raise ArgusError(f"Cannot open log file {log_path}: {log_err}")
                log.info("init started")
                warning = key_permission_warning(key_path)
                if warning:
                    log.warning(warning)
                try:
                    result = create_baseline(
                        directory,
                        baseline_path,
                        key_path,
                        excludes,
                        skip_paths=[log_path],
                        include_defaults=include_defaults,
                    )
                except ArgusError as exc:
                    log.error("Error: %s", exc)
                    log_outcome("init", 2)
                    raise
                log.info("Baseline created for %s: %d entries", safe(Path(directory).resolve()), result.entries)
                for path, why in sorted(result.unreadable.items()):
                    log.warning("Unreadable during init: %s (%s)", safe(path), why)
                code = 2 if result.unreadable else 0
                log_outcome("init", code)
                return result

        def on_success(result):
            self.inspect_baseline()
            self.changes_view.clear_results()
            self.log_view.set_log_path(log_path)
            key_note = "Created new key." if result.key_created else "Reused existing key."
            if result.unreadable:
                self.changes_view.set_banner(
                    "warning",
                    "Baseline Created With Unreadable Paths",
                    f"{result.entries} entries saved. {key_note} {len(result.unreadable)} path(s) could not be read.",
                )
            else:
                self.changes_view.set_banner(
                    "clean",
                    "Baseline Created",
                    f"{result.entries} entries signed and saved. {key_note}",
                )

        self._run_worker(
            task,
            on_success,
            lambda exc: self._handle_operation_error("init", exc),
        )

    # ---------------------------------------------------------------- check

    def start_check(self):
        """Verify the baseline and scan the monitored directory in the background."""
        baseline_path = self.baseline_path
        key_path = self.key_path
        log_path = self.log_path

        def task():
            with audit_session(log_path) as log_err:
                if log_err:
                    raise ArgusError(f"Cannot open log file {log_path}: {log_err}")
                log.info("check started")
                warning = key_permission_warning(key_path)
                if warning:
                    log.warning(warning)
                try:
                    payload, _ = open_baseline(baseline_path, key_path)
                    log.info("Scanning %s", safe(payload["root"]))
                    _, changes = compare_to_baseline(payload, [baseline_path, key_path, log_path])
                except (TamperError, RootMissingError) as exc:
                    log.critical("ALERT: %s", exc)
                    log_outcome("check", 1)
                    raise
                except ArgusError as exc:
                    log.error("Error: %s", exc)
                    log_outcome("check", 2)
                    raise
                log_changes(changes)
                code = 1 if changes.has_changes else (2 if changes.unreadable else 0)
                log_outcome("check", code)
                return payload, changes

        def on_success(outcome):
            payload, changes = outcome
            self._refresh_key_warning()
            self._show_payload_info(payload)
            self.changes_view.set_changes(changes)
            self.log_view.set_log_path(log_path)

        self._run_worker(
            task,
            on_success,
            lambda exc: self._handle_operation_error("check", exc),
        )

    # ---------------------------------------------------------------- update

    def start_update(self, skip_confirm=False):
        """Compare against the baseline, ask for confirmation, and update the baseline."""
        baseline_path = self.baseline_path
        key_path = self.key_path
        log_path = self.log_path

        def scan_task():
            with audit_session(log_path) as log_err:
                if log_err:
                    raise ArgusError(f"Cannot open log file {log_path}: {log_err}")
                log.info("update started")
                warning = key_permission_warning(key_path)
                if warning:
                    log.warning(warning)
                try:
                    payload, key = open_baseline(baseline_path, key_path)
                    new_scan, changes = compare_to_baseline(payload, [baseline_path, key_path, log_path])
                except TamperError as exc:
                    log.critical("ALERT: %s", exc)
                    log_outcome("update", 1)
                    raise
                except ArgusError as exc:
                    log.error("Error: %s", exc)
                    log_outcome("update", 2)
                    raise
                log_changes(changes)
                if not changes.has_changes:
                    log_outcome("update", 2 if changes.unreadable else 0)
                return payload, key, new_scan, changes

        def on_scan_done(outcome):
            payload, key, new_scan, changes = outcome
            self._show_payload_info(payload)
            self.changes_view.set_changes(changes)
            self.log_view.set_log_path(log_path)

            if not changes.has_changes:
                return

            if not skip_confirm:
                summary = (
                    f"{len(changes.modified)} modified, {len(changes.added)} added, "
                    f"{len(changes.deleted)} deleted, {len(changes.renamed)} renamed, "
                    f"{len(changes.meta)} metadata, {len(changes.unreadable)} unreadable."
                )
                reply = QMessageBox.question(
                    self,
                    "Confirm Baseline Update",
                    f"Accept these changes as the new baseline?\n\n{summary}",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if reply != QMessageBox.Yes:
                    with audit_session(log_path):
                        log_outcome("update", 1)
                    self.log_view.set_log_path(log_path)
                    return

            self._commit_update(payload, new_scan, changes.unreadable, baseline_path, key, log_path)

        self._run_worker(
            scan_task,
            on_scan_done,
            lambda exc: self._handle_operation_error("update", exc),
        )

    def _commit_update(self, payload, new_scan, unreadable, baseline_path, key, log_path):
        def write_task():
            with audit_session(log_path) as log_err:
                if log_err:
                    raise ArgusError(f"Cannot open log file {log_path}: {log_err}")
                entries = accept_changes(payload, new_scan, unreadable, baseline_path, key)
                log.warning("Baseline UPDATED: %d entries (changes accepted)", entries)
                log_outcome("update", 2 if unreadable else 0)
                return entries

        def on_written(entries):
            self.inspect_baseline()
            self.changes_view.clear_results()
            self.changes_view.set_banner(
                "warning" if unreadable else "clean",
                "Baseline Updated",
                f"Saved {entries} entries to {baseline_path}.",
            )
            self.log_view.set_log_path(log_path)

        self._run_worker(
            write_task,
            on_written,
            lambda exc: self._handle_operation_error("update", exc),
        )

    def _handle_operation_error(self, command, exc):
        self._refresh_key_warning()
        self.log_view.set_log_path(self.log_path)
        if isinstance(exc, (TamperError, RootMissingError)):
            self.changes_view.clear_results()
            self.changes_view.set_banner("alert", f"ALERT ({command})", str(exc))
        elif isinstance(exc, ArgusError):
            self.changes_view.set_banner("error", f"Error ({command})", str(exc))
        else:
            self.changes_view.set_banner("error", f"Unexpected Error ({type(exc).__name__})", str(exc))

    def toggle_fullscreen(self):
        """Toggle between fullscreen and normal windowed mode (F11)."""
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()
        self._save_window_state()

    def _current_window_mode(self):
        if self.isFullScreen():
            return "fullscreen"
        if self.isMaximized():
            return "maximized"
        return "windowed"

    def _save_window_state(self):
        if self._restoring_state:
            return
        mode = self._current_window_mode()
        self._settings.setValue("window/mode", mode)
        if mode == "windowed":
            self._settings.setValue("window/geometry", self.saveGeometry())
        self._settings.sync()

    def _restore_window_state(self):
        self._restoring_state = True
        try:
            geometry = self._settings.value("window/geometry")
            if geometry is not None:
                self.restoreGeometry(geometry)
            mode = self._settings.value("window/mode", "windowed")
            if mode == "fullscreen":
                self.setWindowState((self.windowState() & ~Qt.WindowMaximized) | Qt.WindowFullScreen)
            elif mode == "maximized":
                self.setWindowState((self.windowState() & ~Qt.WindowFullScreen) | Qt.WindowMaximized)
            else:
                self.setWindowState(self.windowState() & ~(Qt.WindowFullScreen | Qt.WindowMaximized))
        finally:
            self._restoring_state = False

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self._save_window_state()

    def closeEvent(self, event):
        if self._system_hints is not None:
            try:
                self._system_hints.colorSchemeChanged.disconnect(self._on_system_color_scheme_changed)
            except (RuntimeError, TypeError):
                pass
            self._system_hints = None
        self._save_window_state()
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait()
        super().closeEvent(event)
