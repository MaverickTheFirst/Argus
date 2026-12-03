"""Modern modal dialog for configuring Argus baseline initialization."""

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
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
        self.setMinimumWidth(580)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(18)

        title = QLabel("Initialize Signed Baseline")
        title.setObjectName("dialogTitle")
        subtitle = QLabel("Fingerprint a trusted directory with SHA-256 and protect the snapshot with HMAC-SHA256.")
        subtitle.setObjectName("dialogSubtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        paths_card = QFrame()
        paths_card.setObjectName("card")
        form = QFormLayout(paths_card)
        form.setContentsMargins(18, 18, 18, 18)
        form.setSpacing(14)

        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText("/path/to/directory")
        self.dir_edit.setClearButtonEnabled(True)
        dir_browse = QPushButton("Browse...")
        dir_browse.setCursor(Qt.PointingHandCursor)
        dir_browse.clicked.connect(self._browse_directory)
        form.addRow("Monitored Directory:", self._row(self.dir_edit, dir_browse))

        self.baseline_edit = QLineEdit(baseline_path)
        self.baseline_edit.setClearButtonEnabled(True)
        base_browse = QPushButton("Browse...")
        base_browse.setCursor(Qt.PointingHandCursor)
        base_browse.clicked.connect(self._browse_baseline)
        form.addRow("Baseline File:", self._row(self.baseline_edit, base_browse))

        self.key_edit = QLineEdit(key_path)
        self.key_edit.setClearButtonEnabled(True)
        key_browse = QPushButton("Browse...")
        key_browse.setCursor(Qt.PointingHandCursor)
        key_browse.clicked.connect(self._browse_key)
        form.addRow("HMAC Key File:", self._row(self.key_edit, key_browse))
        layout.addWidget(paths_card)

        excl_card = QFrame()
        excl_card.setObjectName("card")
        excl_layout = QVBoxLayout(excl_card)
        excl_layout.setContentsMargins(18, 16, 18, 18)
        excl_layout.setSpacing(12)

        excl_label = QLabel("EXCLUSION PATTERNS")
        excl_label.setObjectName("sectionHeader")
        excl_label.setWordWrap(False)
        excl_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        excl_hint = QLabel("Shell wildcards matched against individual file or folder names.")
        excl_hint.setObjectName("dialogSubtitle")
        excl_layout.addWidget(excl_label)
        excl_layout.addWidget(excl_hint)

        excl_input_row = QHBoxLayout()
        excl_input_row.setSpacing(8)
        self.pattern_edit = QLineEdit()
        self.pattern_edit.setPlaceholderText("Add pattern (e.g. *.log, .git, build)...")
        self.pattern_edit.setClearButtonEnabled(True)
        self.pattern_edit.returnPressed.connect(self._add_pattern)

        add_btn = QPushButton("Add")
        add_btn.setCursor(Qt.PointingHandCursor)
        add_btn.clicked.connect(self._add_pattern)

        remove_btn = QPushButton("Remove")
        remove_btn.setCursor(Qt.PointingHandCursor)
        remove_btn.clicked.connect(self._remove_selected)

        reset_btn = QPushButton("Reset Defaults")
        reset_btn.setCursor(Qt.PointingHandCursor)
        reset_btn.clicked.connect(self._reset_defaults)

        excl_input_row.addWidget(self.pattern_edit, 1)
        excl_input_row.addWidget(add_btn)
        excl_input_row.addWidget(remove_btn)
        excl_input_row.addWidget(reset_btn)
        excl_layout.addLayout(excl_input_row)

        self.exclude_list = QListWidget()
        self.exclude_list.setMaximumHeight(145)
        self._reset_defaults()
        excl_layout.addWidget(self.exclude_list)
        layout.addWidget(excl_card)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok_btn = buttons.button(QDialogButtonBox.Ok)
        ok_btn.setText("Create Baseline")
        ok_btn.setObjectName("primaryButton")
        ok_btn.setCursor(Qt.PointingHandCursor)
        buttons.button(QDialogButtonBox.Cancel).setCursor(Qt.PointingHandCursor)
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _row(edit, button):
        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(edit, 1)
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
