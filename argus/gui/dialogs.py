"""Dialogs for configuring Argus baseline initialization."""

import os

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ..scanner import DEFAULT_EXCLUDES


class InitBaselineDialog(QDialog):
    """Modal dialog for choosing a monitored directory, output paths, and exclusions."""

    def __init__(self, baseline_path, key_path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Initialize Signed Baseline")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText("/path/to/directory")
        dir_browse = QPushButton("Browse...")
        dir_browse.clicked.connect(self._browse_directory)
        form.addRow("Directory to monitor:", self._row(self.dir_edit, dir_browse))

        self.baseline_edit = QLineEdit(baseline_path)
        base_browse = QPushButton("Browse...")
        base_browse.clicked.connect(self._browse_baseline)
        form.addRow("Baseline file:", self._row(self.baseline_edit, base_browse))

        self.key_edit = QLineEdit(key_path)
        key_browse = QPushButton("Browse...")
        key_browse.clicked.connect(self._browse_key)
        form.addRow("HMAC key file:", self._row(self.key_edit, key_browse))

        layout.addLayout(form)

        excl_label = QLabel("Exclusion patterns (shell wildcards matched against file/folder names):")
        layout.addWidget(excl_label)

        excl_input_row = QHBoxLayout()
        self.pattern_edit = QLineEdit()
        self.pattern_edit.setPlaceholderText('e.g. *.log, .git, __pycache__')
        self.pattern_edit.returnPressed.connect(self._add_pattern)
        add_btn = QPushButton("Add")
        add_btn.clicked.connect(self._add_pattern)
        remove_btn = QPushButton("Remove Selected")
        remove_btn.clicked.connect(self._remove_selected)
        reset_btn = QPushButton("Reset Defaults")
        reset_btn.clicked.connect(self._reset_defaults)
        excl_input_row.addWidget(self.pattern_edit)
        excl_input_row.addWidget(add_btn)
        excl_input_row.addWidget(remove_btn)
        excl_input_row.addWidget(reset_btn)
        layout.addLayout(excl_input_row)

        self.exclude_list = QListWidget()
        self.exclude_list.setMaximumHeight(130)
        self._reset_defaults()
        layout.addWidget(self.exclude_list)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok_btn = buttons.button(QDialogButtonBox.Ok)
        ok_btn.setText("Create Baseline")
        ok_btn.setObjectName("primaryButton")
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _row(edit, button):
        row = QHBoxLayout()
        row.addWidget(edit)
        row.addWidget(button)
        return row

    def _browse_directory(self):
        chosen = QFileDialog.getExistingDirectory(self, "Select Directory to Monitor", self.dir_edit.text())
        if chosen:
            self.dir_edit.setText(chosen)

    def _browse_baseline(self):
        chosen, _ = QFileDialog.getSaveFileName(self, "Baseline File Path", self.baseline_edit.text(), "JSON (*.json);;All Files (*)")
        if chosen:
            self.baseline_edit.setText(chosen)

    def _browse_key(self):
        chosen, _ = QFileDialog.getSaveFileName(self, "HMAC Key File Path", self.key_edit.text(), "Key Files (*.key);;All Files (*)")
        if chosen:
            self.key_edit.setText(chosen)

    def _add_pattern(self):
        pat = self.pattern_edit.text().strip()
        if not pat:
            return
        existing = {self.exclude_list.item(i).text() for i in range(self.exclude_list.count())}
        if pat not in existing:
            self.exclude_list.addItem(pat)
        self.pattern_edit.clear()

    def _remove_selected(self):
        for item in self.exclude_list.selectedItems():
            self.exclude_list.takeItem(self.exclude_list.row(item))

    def _reset_defaults(self):
        self.exclude_list.clear()
        for pat in DEFAULT_EXCLUDES:
            self.exclude_list.addItem(pat)

    def _validate_and_accept(self):
        directory = self.dir_edit.text().strip()
        if not directory:
            QMessageBox.warning(self, "Missing Directory", "Please select a directory to monitor.")
            return
        if not os.path.isdir(directory):
            QMessageBox.warning(self, "Invalid Directory", f"{directory} is not an existing directory.")
            return
        if not self.baseline_edit.text().strip() or not self.key_edit.text().strip():
            QMessageBox.warning(self, "Missing Path", "Baseline and key file paths are required.")
            return
        self.accept()

    def values(self):
        """Return (directory, baseline_path, key_path, exclusions)."""
        excludes = [self.exclude_list.item(i).text() for i in range(self.exclude_list.count())]
        return (
            self.dir_edit.text().strip(),
            self.baseline_edit.text().strip(),
            self.key_edit.text().strip(),
            excludes,
        )
