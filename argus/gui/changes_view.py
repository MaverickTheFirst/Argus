"""Modern widget for displaying integrity check banners, category filters, and change rows."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontDatabase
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
from .theme import get_theme

CATEGORIES = ("All", "Modified", "Added", "Deleted", "Renamed", "Metadata", "Unreadable")


class ChangesWidget(QWidget):
    """Displays status hero banners, category filter chips, search, and a clean diff table."""

    def __init__(self, parent=None, theme="dark"):
        super().__init__(parent)
        self._rows = []
        self._active_category = "All"
        self._theme_name = theme
        self._last_banner = ("neutral", "Ready", "Initialize a baseline or run Check Integrity to verify files.")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 22, 22, 22)
        layout.setSpacing(18)

        self.banner = QFrame()
        banner_layout = QVBoxLayout(self.banner)
        banner_layout.setContentsMargins(20, 16, 20, 16)
        banner_layout.setSpacing(6)
        self.banner_title = QLabel("Ready")
        self.banner_detail = QLabel("Initialize a baseline or run Check Integrity to inspect your monitored directory.")
        self.banner_detail.setWordWrap(True)
        banner_layout.addWidget(self.banner_title)
        banner_layout.addWidget(self.banner_detail)
        layout.addWidget(self.banner)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)
        self._filter_group = QButtonGroup(self)
        self._filter_group.setExclusive(True)
        self._filter_buttons = {}
        for category in CATEGORIES:
            btn = QPushButton(category)
            btn.setCheckable(True)
            btn.setProperty("filterChip", True)
            btn.setCursor(Qt.PointingHandCursor)
            if category == "All":
                btn.setChecked(True)
            btn.clicked.connect(lambda checked=False, c=category: self._set_category(c))
            self._filter_group.addButton(btn)
            self._filter_buttons[category] = btn
            filter_row.addWidget(btn)

        filter_row.addStretch()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search path or detail...")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumWidth(230)
        self.search_edit.textChanged.connect(self._refresh_table)
        filter_row.addWidget(self.search_edit)
        layout.addLayout(filter_row)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Category", "Path", "Details"])
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(44)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        self._mono_font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        if self._mono_font.pointSize() > 0:
            self._mono_font.setPointSize(self._mono_font.pointSize() + 1)
        self.set_banner("neutral", "Ready", "Initialize a baseline or run Check Integrity to verify files.")
        self._update_chip_labels()

    def set_theme(self, theme_name):
        """Update banner and table colors for the given theme ('dark' or 'light')."""
        self._theme_name = theme_name
        self.set_banner(*self._last_banner)
        self._refresh_table()

    def set_banner(self, kind, title, detail):
        """Update the hero status banner style and message."""
        self._last_banner = (kind, title, detail)
        theme = get_theme(self._theme_name)
        fg, bg, border, accent = theme["banner_styles"][kind]
        self.banner.setStyleSheet(
            f"QFrame {{ background-color: {bg}; border: 1px solid {border}; "
            f"border-left: 4px solid {accent}; border-radius: 10px; }}"
        )
        self.banner_title.setStyleSheet(
            f"font-size: 17px; font-weight: 700; color: {fg}; border: none; background: transparent;"
        )
        self.banner_detail.setStyleSheet(
            f"font-size: 14px; color: {theme['banner_detail']}; border: none; background: transparent;"
        )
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
        theme = get_theme(self._theme_name)
        category_styles = theme["category_styles"]
        detail_color = QColor(theme["text_detail"])
        self.table.setRowCount(len(filtered))
        for idx, (category, path_text, detail_text) in enumerate(filtered):
            cat_item = QTableWidgetItem(category)
            fg_hex, bg_hex = category_styles[category]
            cat_item.setForeground(QColor(fg_hex))
            cat_item.setBackground(QColor(bg_hex))
            cat_item.setTextAlignment(Qt.AlignCenter)
            font = cat_item.font()
            font.setBold(True)
            cat_item.setFont(font)

            path_item = QTableWidgetItem(path_text)
            path_item.setFont(self._mono_font)
            detail_item = QTableWidgetItem(detail_text)
            detail_item.setForeground(detail_color)

            self.table.setItem(idx, 0, cat_item)
            self.table.setItem(idx, 1, path_item)
            self.table.setItem(idx, 2, detail_item)
