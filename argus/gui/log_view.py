"""Read-only viewer for the UTC audit log file."""

from pathlib import Path

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

LEVELS = ("ALL", "INFO", "WARNING", "ERROR", "CRITICAL")


class LogViewerWidget(QWidget):
    """Displays and filters lines from the Argus audit log file."""

    def __init__(self, log_path="argus.log", parent=None):
        super().__init__(parent)
        self._log_path = log_path

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Level:"))
        self.level_combo = QComboBox()
        self.level_combo.addItems(LEVELS)
        self.level_combo.currentTextChanged.connect(self.refresh)
        controls.addWidget(self.level_combo)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search log entries...")
        self.search_edit.textChanged.connect(self.refresh)
        controls.addWidget(self.search_edit)

        self.path_label = QLabel()
        self.path_label.setStyleSheet("color: #94a3b8;")
        controls.addWidget(self.path_label)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.refresh)
        controls.addWidget(refresh_btn)
        layout.addLayout(controls)

        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        layout.addWidget(self.text)

        self.set_log_path(log_path)

    def set_log_path(self, log_path):
        """Point the viewer at a new audit log file and reload it."""
        self._log_path = log_path
        self.path_label.setText(f"File: {log_path}")
        self.refresh()

    def refresh(self):
        """Reload and filter the audit log file."""
        path = Path(self._log_path)
        if not path.exists():
            self.text.setPlainText("No audit log file found at this path yet.")
            return
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            self.text.setPlainText(f"Could not read log file: {exc.strerror or exc}")
            return

        level = self.level_combo.currentText()
        needle = self.search_edit.text().strip().lower()
        matched = [
            line for line in lines
            if (level == "ALL" or f" UTC {level} " in line)
            and (not needle or needle in line.lower())
        ]
        self.text.setPlainText("\n".join(matched) if matched else "No matching log entries.")
