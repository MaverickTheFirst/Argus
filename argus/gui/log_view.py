"""Modern read-only UTC audit log viewer with severity syntax highlighting."""

import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QSyntaxHighlighter, QTextCharFormat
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

from .theme import get_theme

LEVELS = ("ALL", "INFO", "WARNING", "ERROR", "CRITICAL")


class AuditLogHighlighter(QSyntaxHighlighter):
    """Colorizes UTC timestamps and severity levels in the audit log view."""

    _LINE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3} UTC)\s+(INFO|WARNING|ERROR|CRITICAL)\b")

    def __init__(self, document, theme="dark"):
        super().__init__(document)
        self._ts_fmt = QTextCharFormat()
        self._level_fmts = {}
        self.set_theme(theme)

    def set_theme(self, theme_name):
        """Update highlight colors for 'dark' or 'light' mode and rehighlight."""
        log_colors = get_theme(theme_name)["log_colors"]
        self._ts_fmt = QTextCharFormat()
        self._ts_fmt.setForeground(QColor(log_colors["timestamp"]))

        self._level_fmts = {}
        for level in ("INFO", "WARNING", "ERROR", "CRITICAL"):
            color, bold = log_colors[level]
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            if bold:
                fmt.setFontWeight(QFont.Weight.Bold)
            self._level_fmts[level] = fmt
        self.rehighlight()

    def highlightBlock(self, text):
        match = self._LINE_RE.match(text)
        if not match:
            return
        self.setFormat(match.start(1), match.end(1) - match.start(1), self._ts_fmt)
        level = match.group(2)
        self.setFormat(match.start(2), match.end(2) - match.start(2), self._level_fmts[level])


class LogViewerWidget(QWidget):
    """Displays, filters, and highlights lines from the Argus audit log file."""

    def __init__(self, log_path="argus.log", parent=None):
        super().__init__(parent)
        self._log_path = log_path

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(16)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        level_label = QLabel("Severity:")
        level_label.setObjectName("fieldLabel")
        controls.addWidget(level_label)

        self.level_combo = QComboBox()
        self.level_combo.addItems(LEVELS)
        self.level_combo.currentTextChanged.connect(self.refresh)
        controls.addWidget(self.level_combo)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search audit log entries...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(180)
        self.search_edit.textChanged.connect(self.refresh)
        controls.addWidget(self.search_edit, 1)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setCursor(Qt.PointingHandCursor)
        refresh_btn.clicked.connect(self.refresh)
        controls.addWidget(refresh_btn)
        layout.addLayout(controls)

        self.path_label = QLabel()
        self.path_label.setObjectName("monoValue")
        self.path_label.setWordWrap(True)
        self.path_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.path_label)

        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        mono = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        if mono.pointSize() > 0:
            mono.setPointSize(mono.pointSize() + 1)
        self.text.setFont(mono)
        self._highlighter = AuditLogHighlighter(self.text.document())
        layout.addWidget(self.text, 1)

        self.set_log_path(log_path)

    def set_theme(self, theme_name):
        """Update syntax highlight colors for the given theme."""
        self._highlighter.set_theme(theme_name)

    def set_log_path(self, log_path):
        """Point the viewer at a new audit log file and reload it."""
        self._log_path = log_path
        self.path_label.setText(log_path)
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
