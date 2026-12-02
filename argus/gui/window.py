"""Main desktop window for Argus file integrity monitoring."""

import logging
import os
from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QGroupBox,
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
from .changes_view import ChangesWidget
from .dialogs import InitBaselineDialog
from .log_view import LogViewerWidget
from .workers import TaskWorker


class ArgusMainWindow(QMainWindow):
    """Primary desktop window coordinating baseline setup, integrity checks, updates, and logs."""

    def __init__(self, baseline_path="baseline.json", key_path="argus.key", log_path="argus.log", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Argus — File Integrity Checker")
        self.resize(980, 680)

        self._worker = None
        self._pending_update = None

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(16, 14, 16, 12)
        root_layout.setSpacing(10)

        root_layout.addWidget(self._build_config_group(baseline_path, key_path, log_path))
        root_layout.addWidget(self._build_info_group())
        root_layout.addLayout(self._build_actions_row())

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        root_layout.addWidget(self.progress)

        self.tabs = QTabWidget()
        self.changes_view = ChangesWidget()
        self.log_view = LogViewerWidget(log_path)
        self.tabs.addTab(self.changes_view, "Integrity Check")
        self.tabs.addTab(self.log_view, "Audit Log")
        root_layout.addWidget(self.tabs, 1)

        self.statusBar().showMessage("Ready")
        self.inspect_baseline()

    def _build_config_group(self, baseline_path, key_path, log_path):
        group = QGroupBox("Workspace Files")
        form = QFormLayout(group)
        form.setSpacing(8)

        self.baseline_edit = QLineEdit(baseline_path)
        self.baseline_edit.editingFinished.connect(self.inspect_baseline)
        base_btn = QPushButton("Browse...")
        base_btn.clicked.connect(self._browse_baseline)
        form.addRow("Baseline:", self._path_row(self.baseline_edit, base_btn))

        self.key_edit = QLineEdit(key_path)
        self.key_edit.editingFinished.connect(self.inspect_baseline)
        key_btn = QPushButton("Browse...")
        key_btn.clicked.connect(self._browse_key)
        form.addRow("HMAC Key:", self._path_row(self.key_edit, key_btn))

        self.log_edit = QLineEdit(log_path)
        self.log_edit.editingFinished.connect(lambda: self.log_view.set_log_path(self.log_path))
        log_btn = QPushButton("Browse...")
        log_btn.clicked.connect(self._browse_log)
        form.addRow("Audit Log:", self._path_row(self.log_edit, log_btn))
        return group

    def _build_info_group(self):
        group = QGroupBox("Baseline Summary")
        form = QFormLayout(group)
        form.setSpacing(4)

        self.info_root = QLabel("—")
        self.info_entries = QLabel("—")
        self.info_exclusions = QLabel("—")
        self.info_key_warning = QLabel("None")
        self.info_key_warning.setWordWrap(True)

        form.addRow("Monitored Root:", self.info_root)
        form.addRow("Tracked Entries:", self.info_entries)
        form.addRow("Exclusions:", self.info_exclusions)
        form.addRow("Key Security:", self.info_key_warning)
        return group

    def _build_actions_row(self):
        row = QHBoxLayout()
        row.setSpacing(10)

        self.init_btn = QPushButton("Initialize Baseline...")
        self.init_btn.clicked.connect(self.open_init_dialog)

        self.check_btn = QPushButton("Check Integrity")
        self.check_btn.setObjectName("primaryButton")
        self.check_btn.clicked.connect(self.start_check)

        self.update_btn = QPushButton("Update Baseline")
        self.update_btn.setObjectName("updateButton")
        self.update_btn.clicked.connect(lambda: self.start_update(skip_confirm=False))

        row.addWidget(self.init_btn)
        row.addWidget(self.check_btn)
        row.addWidget(self.update_btn)
        row.addStretch()
        return row

    @staticmethod
    def _path_row(edit, button):
        row = QHBoxLayout()
        row.addWidget(edit)
        row.addWidget(button)
        return row

    @property
    def baseline_path(self):
        return self.baseline_edit.text().strip()

    @property
    def key_path(self):
        return self.key_edit.text().strip()

    @property
    def log_path(self):
        return self.log_edit.text().strip()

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
        warning = key_permission_warning(self.key_path) if self.key_path else None
        if warning:
            self.info_key_warning.setText(f"WARNING: {warning}")
            self.info_key_warning.setStyleSheet("color: #facc15; font-weight: 600;")
        else:
            self.info_key_warning.setText("OK" if os.path.exists(self.key_path) else "No key file yet")
            self.info_key_warning.setStyleSheet("color: #94a3b8;")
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
            self.statusBar().showMessage("Tamper alert on baseline")
            return
        except ArgusError as exc:
            self._clear_info()
            self.changes_view.clear_results()
            self.changes_view.set_banner("error", "Baseline Error", str(exc))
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
        self.info_exclusions.setText(
            ", ".join(safe(p) for p in payload["exclude"]) if payload["exclude"] else "None"
        )

    def _set_busy(self, busy, message="Ready"):
        for btn in (self.init_btn, self.check_btn, self.update_btn):
            btn.setEnabled(not busy)
        self.progress.setVisible(busy)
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
            else:
                self.changes_view.set_banner(
                    "clean",
                    "Baseline Created",
                    f"{result.entries} entries signed and saved. {key_note}",
                )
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
                self.statusBar().showMessage("Integrity check finished: changes detected")
            elif changes.unreadable:
                self.statusBar().showMessage("Integrity check finished: some paths unreadable")
            else:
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
            self.statusBar().showMessage(f"ALERT during {command}")
        elif isinstance(exc, ArgusError):
            self.changes_view.set_banner("error", f"Error ({command})", str(exc))
            self.statusBar().showMessage(f"Error during {command}")
        else:
            self.changes_view.set_banner("error", f"Unexpected Error ({type(exc).__name__})", str(exc))
            self.statusBar().showMessage(f"Unexpected error during {command}")

    def closeEvent(self, event):
        if self._worker is not None and self._worker.isRunning():
            self._worker.wait()
        super().closeEvent(event)
