"""Widget for displaying integrity check banners, category filters, and change rows."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..formatting import safe
from .theme import BANNER_STYLES, CATEGORY_STYLES

CATEGORIES = ("All", "Modified", "Added", "Deleted", "Renamed", "Metadata", "Unreadable")


class ChangesWidget(QWidget):
    """Displays status banners, category filter chips, search, and diff table for a Changes object."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows = []
        self._active_category = "All"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        self.banner = QFrame()
        banner_layout = QVBoxLayout(self.banner)
        banner_layout.setContentsMargins(12, 10, 12, 10)
        banner_layout.setSpacing(2)
        self.banner_title = QLabel("Ready")
        self.banner_title.setStyleSheet("font-size: 14px; font-weight: 700;")
        self.banner_detail = QLabel("Initialize a baseline or run Check Integrity to inspect your monitored directory.")
        self.banner_detail.setWordWrap(True)
        banner_layout.addWidget(self.banner_title)
        banner_layout.addWidget(self.banner_detail)
        layout.addWidget(self.banner)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)
        self._filter_group = QButtonGroup(self)
        self._filter_group.setExclusive(True)
        self._filter_buttons = {}
        for category in CATEGORIES:
            btn = QPushButton(category)
            btn.setCheckable(True)
            btn.setProperty("filterChip", True)
            if category == "All":
                btn.setChecked(True)
            btn.clicked.connect(lambda checked=False, c=category: self._set_category(c))
            self._filter_group.addButton(btn)
            self._filter_buttons[category] = btn
            filter_row.addWidget(btn)

        filter_row.addStretch()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Filter by path or detail...")
        self.search_edit.setMinimumWidth(220)
        self.search_edit.textChanged.connect(self._refresh_table)
        filter_row.addWidget(self.search_edit)
        layout.addLayout(filter_row)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Category", "Path", "Details"])
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        layout.addWidget(self.table)

        self.set_banner("neutral", "Ready", "Initialize a baseline or run Check Integrity to verify files.")
        self._update_chip_labels()

    def set_banner(self, kind, title, detail):
        """Update the status banner style and message."""
        fg, bg, border = BANNER_STYLES[kind]
        self.banner.setStyleSheet(
            f"QFrame {{ background-color: {bg}; border: 1px solid {border}; border-radius: 8px; }}"
        )
        self.banner_title.setStyleSheet(f"font-size: 14px; font-weight: 700; color: {fg}; border: none;")
        self.banner_detail.setStyleSheet("color: #e2e8f0; border: none;")
        self.banner_title.setText(title)
        self.banner_detail.setText(detail)

    def clear_results(self):
        """Clear all displayed diff rows and reset filter counts."""
        self._rows = []
        self._update_chip_labels()
        self._refresh_table()

    def set_changes(self, changes):
        """Populate the table and summary banner from an argus.models.Changes instance."""
        rows = []
        for p in changes.modified:
            rows.append(("Modified", safe(p), "Content hash or file type changed"))
        for p in changes.added:
            rows.append(("Added", safe(p), "New path not present in baseline"))
        for p in changes.deleted:
            rows.append(("Deleted", safe(p), "Path missing since baseline"))
        for old, new in changes.renamed:
            rows.append(("Renamed", f"{safe(old)} -> {safe(new)}", "Unique content match moved"))
        for p, diffs in sorted(changes.meta.items()):
            rows.append(("Metadata", safe(p), "; ".join(diffs)))
        for p, why in sorted(changes.unreadable.items()):
            rows.append(("Unreadable", safe(p), why))

        self._rows = rows
        self._update_chip_labels()
        self._refresh_table()

        if changes.has_changes:
            summary = (
                f"{len(changes.modified)} modified, {len(changes.added)} added, "
                f"{len(changes.deleted)} deleted, {len(changes.renamed)} renamed, "
                f"{len(changes.meta)} metadata, {len(changes.unreadable)} unreadable."
            )
            self.set_banner("alert", "Integrity Changes Detected", summary)
        elif changes.unreadable:
            self.set_banner(
                "warning",
                "Verification Incomplete",
                f"No changes found, but {len(changes.unreadable)} path(s) could not be read.",
            )
        else:
            self.set_banner("clean", "No Changes Detected", "All monitored paths match the signed baseline.")

    def _set_category(self, category):
        self._active_category = category
        self._refresh_table()

    def _update_chip_labels(self):
        counts = {c: 0 for c in CATEGORIES}
        counts["All"] = len(self._rows)
        for cat, _, _ in self._rows:
            counts[cat] += 1
        for cat, btn in self._filter_buttons.items():
            btn.setText(f"{cat} ({counts[cat]})" if counts[cat] or cat == "All" else cat)

    def _refresh_table(self):
        needle = self.search_edit.text().strip().lower()
        filtered = [
            row for row in self._rows
            if (self._active_category == "All" or row[0] == self._active_category)
            and (not needle or needle in row[1].lower() or needle in row[2].lower())
        ]
        self.table.setRowCount(len(filtered))
        for idx, (category, path_text, detail_text) in enumerate(filtered):
            cat_item = QTableWidgetItem(category)
            fg_hex, bg_hex = CATEGORY_STYLES[category]
            cat_item.setForeground(QColor(fg_hex))
            cat_item.setBackground(QColor(bg_hex))
            cat_item.setTextAlignment(Qt.AlignCenter)

            path_item = QTableWidgetItem(path_text)
            detail_item = QTableWidgetItem(detail_text)

            self.table.setItem(idx, 0, cat_item)
            self.table.setItem(idx, 1, path_item)
            self.table.setItem(idx, 2, detail_item)
