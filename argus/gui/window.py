"""Modern desktop main window for Argus file integrity monitoring."""

import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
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
from .branding import create_argus_icon, create_argus_logo_widget, create_moon_icon, create_sun_icon
from .changes_view import ChangesWidget
from .dialogs import InitBaselineDialog
from .log_view import LogViewerWidget
from .theme import build_stylesheet, get_theme
from .workers import TaskWorker


class ArgusMainWindow(QMainWindow):
    """Primary desktop window coordinating baseline setup, integrity checks, updates, and logs."""

    def __init__(self, baseline_path="baseline.json", key_path="argus.key", log_path="argus.log",
                 theme="dark", parent=None):
        super().__init__(parent)
        self.setWindowTitle("ARGUS — File Integrity Checker")
        self.setWindowIcon(create_argus_icon())
        self.resize(1140, 720)
        self.setMinimumSize(900, 580)

        self._worker = None
        self._theme_name = theme
        self._last_pill = ("neutral", "READY")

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
        content_layout.setContentsMargins(18, 16, 18, 16)
        content_layout.setSpacing(0)

        self.tabs = QTabWidget()
        self.changes_view = ChangesWidget(theme=self._theme_name)
        self.log_view = LogViewerWidget(log_path)
        self.tabs.addTab(self.changes_view, "Integrity Check")
        self.tabs.addTab(self.log_view, "Audit Log")
        content_layout.addWidget(self.tabs, 1)

        workspace_layout.addWidget(content, 1)
        shell_layout.addWidget(workspace, 1)

        self.set_theme(self._theme_name)
        self.statusBar().showMessage("Ready")
        self.inspect_baseline()

    def _build_top_bar(self):
        bar = QFrame()
        bar.setObjectName("topBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(20, 12, 20, 12)
        layout.setSpacing(14)

        logo_widget = create_argus_logo_widget(36, parent=bar)
        layout.addWidget(logo_widget)

        brand_col = QVBoxLayout()
        brand_col.setContentsMargins(0, 0, 0, 0)
        brand_col.setSpacing(1)

        self.app_title = QLabel("ARGUS")
        self.app_title.setObjectName("appTitle")
        title_font = QFont("Montserrat", 19)
        title_font.setStyleHint(QFont.SansSerif)
        title_font.setWeight(QFont.Weight.Black)
        title_font.setLetterSpacing(QFont.AbsoluteSpacing, 7)
        self.app_title.setFont(title_font)

        self.app_subtitle = QLabel("FILE INTEGRITY MONITOR")
        self.app_subtitle.setObjectName("appSubtitle")
        sub_font = QFont("Montserrat", 8)
        sub_font.setStyleHint(QFont.SansSerif)
        sub_font.setWeight(QFont.Weight.DemiBold)
        sub_font.setLetterSpacing(QFont.AbsoluteSpacing, 3)
        self.app_subtitle.setFont(sub_font)

        brand_col.addWidget(self.app_title)
        brand_col.addWidget(self.app_subtitle)
        layout.addLayout(brand_col)

        self.status_pill = QLabel("READY")
        self.status_pill.setObjectName("statusPill")
        layout.addWidget(self.status_pill)

        layout.addStretch()

        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("themeButton")
        self.theme_btn.setFixedSize(36, 36)
        self.theme_btn.setIconSize(QSize(20, 20))
        self.theme_btn.setCursor(Qt.PointingHandCursor)
        self.theme_btn.setToolTip("Switch between dark and light themes")
        self.theme_btn.clicked.connect(self.toggle_theme)

        self.init_btn = QPushButton("+ New Baseline...")
        self.init_btn.setCursor(Qt.PointingHandCursor)
        self.init_btn.clicked.connect(self.open_init_dialog)

        self.update_btn = QPushButton("Update Baseline")
        self.update_btn.setObjectName("updateButton")
        self.update_btn.setCursor(Qt.PointingHandCursor)
        self.update_btn.clicked.connect(lambda: self.start_update(skip_confirm=False))

        self.check_btn = QPushButton("Check Integrity")
        self.check_btn.setObjectName("primaryButton")
        self.check_btn.setCursor(Qt.PointingHandCursor)
        self.check_btn.clicked.connect(self.start_check)

        layout.addWidget(self.theme_btn)
        layout.addWidget(self.init_btn)
        layout.addWidget(self.update_btn)
        layout.addWidget(self.check_btn)
        return bar

    def _build_sidebar(self, baseline_path, key_path, log_path):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(316)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        layout.addWidget(self._build_info_card())
        layout.addWidget(self._build_config_card(baseline_path, key_path, log_path))
        layout.addStretch()
        return sidebar

    def _build_info_card(self):
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        header = QLabel("BASELINE SUMMARY")
        header.setObjectName("sectionHeader")
        layout.addWidget(header)

        entries_lbl = QLabel("Tracked Entries")
        entries_lbl.setObjectName("fieldLabel")
        self.info_entries = QLabel("—")
        self.info_entries.setObjectName("kpiValue")
        layout.addWidget(entries_lbl)
        layout.addWidget(self.info_entries)

        root_lbl = QLabel("Monitored Root")
        root_lbl.setObjectName("fieldLabel")
        self.info_root = QLabel("—")
        self.info_root.setObjectName("monoValue")
        self.info_root.setWordWrap(True)
        layout.addWidget(root_lbl)
        layout.addWidget(self.info_root)

        excl_lbl = QLabel("Active Exclusions")
        excl_lbl.setObjectName("fieldLabel")
        self.info_exclusions = QLabel("—")
        self.info_exclusions.setObjectName("monoValue")
        self.info_exclusions.setWordWrap(True)
        layout.addWidget(excl_lbl)
        layout.addWidget(self.info_exclusions)

        key_lbl = QLabel("Key Security")
        key_lbl.setObjectName("fieldLabel")
        self.info_key_warning = QLabel("No key file yet")
        self.info_key_warning.setWordWrap(True)
        layout.addWidget(key_lbl)
        layout.addWidget(self.info_key_warning)
        return card

    def _build_config_card(self, baseline_path, key_path, log_path):
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        header = QLabel("WORKSPACE FILES")
        header.setObjectName("sectionHeader")
        layout.addWidget(header)

        self.baseline_edit = QLineEdit(baseline_path)
        self.baseline_edit.editingFinished.connect(self.inspect_baseline)
        base_btn = QPushButton("...")
        base_btn.setObjectName("iconButton")
        base_btn.setCursor(Qt.PointingHandCursor)
        base_btn.setToolTip("Browse baseline file")
        base_btn.clicked.connect(self._browse_baseline)
        layout.addLayout(self._labeled_path("Baseline", self.baseline_edit, base_btn))

        self.key_edit = QLineEdit(key_path)
        self.key_edit.editingFinished.connect(self.inspect_baseline)
        key_btn = QPushButton("...")
        key_btn.setObjectName("iconButton")
        key_btn.setCursor(Qt.PointingHandCursor)
        key_btn.setToolTip("Browse HMAC key file")
        key_btn.clicked.connect(self._browse_key)
        layout.addLayout(self._labeled_path("HMAC Key", self.key_edit, key_btn))

        self.log_edit = QLineEdit(log_path)
        self.log_edit.editingFinished.connect(lambda: self.log_view.set_log_path(self.log_path))
        log_btn = QPushButton("...")
        log_btn.setObjectName("iconButton")
        log_btn.setCursor(Qt.PointingHandCursor)
        log_btn.setToolTip("Browse audit log file")
        log_btn.clicked.connect(self._browse_log)
        layout.addLayout(self._labeled_path("Audit Log", self.log_edit, log_btn))
        return card

    @staticmethod
    def _labeled_path(title, edit, button):
        col = QVBoxLayout()
        col.setSpacing(4)
        lbl = QLabel(title)
        lbl.setObjectName("fieldLabel")
        col.addWidget(lbl)
        row = QHBoxLayout()
        row.setSpacing(6)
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

    def set_theme(self, theme_name):
        """Apply 'dark' or 'light' mode across the application and all child views."""
        stylesheet = build_stylesheet(theme_name)
        self._theme_name = theme_name
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(stylesheet)
        else:
            self.setStyleSheet(stylesheet)

        theme = get_theme(theme_name)
        self.theme_btn.setText("")
        if theme_name == "dark":
            self.theme_btn.setIcon(create_sun_icon(theme["text_primary"]))
            self.theme_btn.setToolTip("Switch to light mode")
            self.theme_btn.setAccessibleName("Switch to light mode")
        else:
            self.theme_btn.setIcon(create_moon_icon(theme["text_primary"]))
            self.theme_btn.setToolTip("Switch to dark mode")
            self.theme_btn.setAccessibleName("Switch to dark mode")
        self.changes_view.set_theme(theme_name)
        self.log_view.set_theme(theme_name)
        self._set_status_pill(*self._last_pill)
        self._refresh_key_warning()

    def toggle_theme(self):
        """Toggle between dark and light GUI themes."""
        self.set_theme("light" if self._theme_name == "dark" else "dark")

    def _set_status_pill(self, kind, text):
        self._last_pill = (kind, text)
        fg, bg, border = get_theme(self._theme_name)["status_pill_styles"][kind]
        self.status_pill.setText(text)
        self.status_pill.setStyleSheet(
            f"QLabel#statusPill {{ color: {fg}; background-color: {bg}; "
            f"border: 1px solid {border}; border-radius: 11px; padding: 4px 12px; "
            f"font-size: 11px; font-weight: 700; }}"
        )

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
            self.info_key_warning.setStyleSheet(f"color: {theme['key_warning']}; font-size: 12px; font-weight: 600;")
        elif os.path.exists(self.key_path):
            self.info_key_warning.setText("Protected (0600)")
            self.info_key_warning.setStyleSheet(f"color: {theme['key_ok']}; font-size: 12px; font-weight: 600;")
        else:
            self.info_key_warning.setText("No key file yet")
            self.info_key_warning.setStyleSheet(f"color: {theme['key_missing']}; font-size: 12px;")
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
            self._set_status_pill("neutral", "READY")
            return

        try:
            payload, _ = open_baseline(self.baseline_path, self.key_path)
        except TamperError as exc:
            self._clear_info()
            self.changes_view.clear_results()
            self.changes_view.set_banner("alert", "ALERT: Baseline Tamper Detected", str(exc))
            self._set_status_pill("alert", "TAMPER ALERT")
            self.statusBar().showMessage("Tamper alert on baseline")
            return
        except ArgusError as exc:
            self._clear_info()
            self.changes_view.clear_results()
            self.changes_view.set_banner("error", "Baseline Error", str(exc))
            self._set_status_pill("error", "ERROR")
            self.statusBar().showMessage("Baseline error")
            return

        self._show_payload_info(payload)

    def _clear_info(self):
        self.info_root.setText("—")
        self.info_entries.setText("—")
        self.info_exclusions.setText("—")

    def _show_payload_info(self, payload):
        self.info_root.setText(safe(payload["root"]))
        self.info_entries.setText(str(len(payload["files"])))
        excludes = payload["exclude"]
        if not excludes:
            self.info_exclusions.setText("None")
        elif len(excludes) <= 5:
            self.info_exclusions.setText(", ".join(safe(p) for p in excludes))
        else:
            shown = ", ".join(safe(p) for p in excludes[:4])
            self.info_exclusions.setText(f"{shown} (+{len(excludes) - 4} more)")
            self.info_exclusions.setToolTip(", ".join(safe(p) for p in excludes))

    def _set_busy(self, busy, message="Ready"):
        for btn in (self.init_btn, self.check_btn, self.update_btn):
            btn.setEnabled(not busy)
        self.progress.setVisible(busy)
        if busy:
            self._set_status_pill("busy", "WORKING")
        self.statusBar().showMessage(message)

    def _run_worker(self, fn, on_success, on_failure, status_message):
        if self._worker is not None and self._worker.isRunning():
            return
        self._set_busy(True, status_message)
        worker = TaskWorker(fn, parent=self)
        self._worker = worker
        outcome = {}

        def on_succeeded(res):
            outcome["result"] = res

        def on_failed(exc):
            outcome["error"] = exc

        def on_finished():
            self._set_busy(False, self.statusBar().currentMessage())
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
                self._set_status_pill("warning", "PARTIAL")
            else:
                self.changes_view.set_banner(
                    "clean",
                    "Baseline Created",
                    f"{result.entries} entries signed and saved. {key_note}",
                )
                self._set_status_pill("clean", "PROTECTED")
            self.statusBar().showMessage(f"Baseline created ({result.entries} entries)")

        self._run_worker(
            task,
            on_success,
            lambda exc: self._handle_operation_error("init", exc),
            "Creating signed baseline...",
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
            if changes.has_changes:
                self._set_status_pill("alert", "CHANGES DETECTED")
                self.statusBar().showMessage("Integrity check finished: changes detected")
            elif changes.unreadable:
                self._set_status_pill("warning", "UNREADABLE PATHS")
                self.statusBar().showMessage("Integrity check finished: some paths unreadable")
            else:
                self._set_status_pill("clean", "CLEAN")
                self.statusBar().showMessage("Integrity check finished: clean")

        self._run_worker(
            task,
            on_success,
            lambda exc: self._handle_operation_error("check", exc),
            "Scanning monitored directory...",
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
                self._set_status_pill("warning" if changes.unreadable else "clean", "NO CHANGES")
                self.statusBar().showMessage("No changes to accept")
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
                    self._set_status_pill("alert", "CHANGES DETECTED")
                    self.statusBar().showMessage("Baseline update aborted")
                    return

            self._commit_update(payload, new_scan, changes.unreadable, baseline_path, key, log_path)

        self._run_worker(
            scan_task,
            on_scan_done,
            lambda exc: self._handle_operation_error("update", exc),
            "Checking for changes to update...",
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
            self._set_status_pill("warning" if unreadable else "clean", "UPDATED")
            self.log_view.set_log_path(log_path)
            self.statusBar().showMessage(f"Baseline updated ({entries} entries)")

        self._run_worker(
            write_task,
            on_written,
            lambda exc: self._handle_operation_error("update", exc),
            "Saving updated baseline...",
        )

    def _handle_operation_error(self, command, exc):
        self._refresh_key_warning()
        self.log_view.set_log_path(self.log_path)
        if isinstance(exc, (TamperError, RootMissingError)):
            self.changes_view.clear_results()
            self.changes_view.set_banner("alert", f"ALERT ({command})", str(exc))
            self._set_status_pill("alert", "ALERT")
            self.statusBar().showMessage(f"ALERT during {command}")
        elif isinstance(exc, ArgusError):
            self.changes_view.set_banner("error", f"Error ({command})", str(exc))
            self._set_status_pill("error", "ERROR")
            self.statusBar().showMessage(f"Error during {command}")
        else:
            self.changes_view.set_banner("error", f"Unexpected Error ({type(exc).__name__})", str(exc))
            self._set_status_pill("error", "ERROR")
            self.statusBar().showMessage(f"Unexpected error during {command}")

    def closeEvent(self, event):
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait()
        super().closeEvent(event)
