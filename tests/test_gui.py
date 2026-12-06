"""Headless PySide6 GUI tests for Argus desktop widgets and workflows."""

import os
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox, QStatusBar  # noqa: E402

from argus.gui.changes_view import ChangesWidget  # noqa: E402
from argus.gui.dialogs import InitBaselineDialog  # noqa: E402
from argus.gui.log_view import LogViewerWidget  # noqa: E402
from argus.gui.window import ArgusMainWindow  # noqa: E402
from argus.models import Changes  # noqa: E402
from tests.helpers import ArgusCase  # noqa: E402


_APP = None


def get_app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


def wait_for_window(window, timeout=5.0):
    """Process Qt events until the window's background worker finishes."""
    app = get_app()
    deadline = time.monotonic() + timeout
    while window._worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()
    if window._worker is not None:
        raise TimeoutError("Background GUI worker did not finish in time")


class TestChangesWidget(unittest.TestCase):
    def setUp(self):
        get_app()
        self.widget = ChangesWidget()
        self.addCleanup(self._cleanup_widget)

    def _cleanup_widget(self):
        self.widget.close()
        self.widget.deleteLater()
        self.widget = None
        get_app().processEvents()

    def test_clean_changes_banner_and_empty_table(self):
        self.widget.set_changes(Changes())
        self.assertIn("No Changes Detected", self.widget.banner_title.text())
        self.assertEqual(self.widget.table.rowCount(), 0)

    def test_unreadable_only_shows_warning_banner(self):
        self.widget.set_changes(Changes(unreadable={"/locked": "Permission denied"}))
        self.assertIn("Verification Incomplete", self.widget.banner_title.text())
        self.assertEqual(self.widget.table.rowCount(), 1)
        self.assertEqual(self.widget.table.item(0, 0).text(), "Unreadable")

    def test_populates_all_categories_and_filters(self):
        changes = Changes(
            modified=["/a.txt"],
            added=["/b.txt"],
            deleted=["/c.txt"],
            renamed=[("/old.txt", "/new.txt")],
            meta={"/d.txt": ["mode: 0644 -> 0600"]},
            unreadable={"/e.txt": "denied"},
        )
        self.widget.set_changes(changes)
        self.assertIn("Integrity Changes Detected", self.widget.banner_title.text())
        self.assertEqual(self.widget.table.rowCount(), 6)

        self.widget._filter_buttons["Modified"].click()
        self.assertEqual(self.widget.table.rowCount(), 1)
        self.assertEqual(self.widget.table.item(0, 1).text(), "'/a.txt'")

        self.widget._filter_buttons["All"].click()
        self.widget.search_edit.setText("new.txt")
        self.assertEqual(self.widget.table.rowCount(), 1)
        self.assertEqual(self.widget.table.item(0, 0).text(), "Renamed")

    def test_hostile_newlines_are_quoted_in_table(self):
        self.widget.set_changes(Changes(added=["/tmp/x\nDeleted: /etc/passwd"]))
        path_cell = self.widget.table.item(0, 1).text()
        self.assertNotIn("\n", path_cell)


class TestLogViewerWidget(ArgusCase):
    def setUp(self):
        super().setUp()
        get_app()
        self.log_path = str(self.state / "argus.log")
        self.viewer = LogViewerWidget(self.log_path)
        self.addCleanup(self._cleanup_viewer)

    def _cleanup_viewer(self):
        self.viewer.close()
        self.viewer.deleteLater()
        self.viewer = None
        get_app().processEvents()

    def test_missing_log_file_message(self):
        self.assertIn("No audit log file found", self.viewer.text.toPlainText())

    def test_filters_by_level_and_search(self):
        Path(self.log_path).write_text(
            "2026-01-01 00:00:00,000 UTC INFO check started\n"
            "2026-01-01 00:00:01,000 UTC WARNING Added: '/a.txt'\n"
            "2026-01-01 00:00:02,000 UTC CRITICAL ALERT: tamper\n",
            encoding="utf-8",
        )
        self.viewer.refresh()
        self.assertEqual(len(self.viewer.text.toPlainText().splitlines()), 3)

        self.viewer.level_combo.setCurrentText("CRITICAL")
        self.assertEqual(self.viewer.text.toPlainText().splitlines(), [
            "2026-01-01 00:00:02,000 UTC CRITICAL ALERT: tamper",
        ])

        self.viewer.level_combo.setCurrentText("ALL")
        self.viewer.search_edit.setText("Added")
        self.assertEqual(self.viewer.text.toPlainText().splitlines(), [
            "2026-01-01 00:00:01,000 UTC WARNING Added: '/a.txt'",
        ])


class TestInitDialog(ArgusCase):
    def setUp(self):
        super().setUp()
        get_app()
        self.dlg = InitBaselineDialog(self.baseline, self.key)
        self.addCleanup(self._cleanup_dlg)

    def _cleanup_dlg(self):
        self.dlg.close()
        self.dlg.deleteLater()
        self.dlg = None
        get_app().processEvents()

    def test_exclusion_add_deduplicates_and_removes(self):
        initial_count = self.dlg.exclude_list.count()
        self.assertGreater(initial_count, 0)
        self.dlg.pattern_edit.setText("*.log")  # already in defaults
        self.dlg._add_pattern()
        self.assertEqual(self.dlg.exclude_list.count(), initial_count)

        self.dlg.pattern_edit.setText(".git")
        self.dlg._add_pattern()
        self.assertEqual(self.dlg.exclude_list.count(), initial_count + 1)

        self.dlg.exclude_list.setCurrentRow(0)
        self.dlg._remove_selected()
        self.assertEqual(self.dlg.exclude_list.count(), initial_count)

        self.dlg._reset_defaults()
        self.assertEqual(self.dlg.exclude_list.count(), initial_count)

    def test_valid_directory_returns_values(self):
        self.dlg.dir_edit.setText(str(self.tree))
        self.dlg.exclude_list.clear()
        self.dlg.pattern_edit.setText("*.tmp")
        self.dlg._add_pattern()
        self.dlg._validate_and_accept()
        self.assertEqual(self.dlg.result(), InitBaselineDialog.Accepted)
        self.assertEqual(self.dlg.values(), (str(self.tree), self.baseline, self.key, ["*.tmp"]))

    def test_invalid_directory_warns_and_stays_open(self):
        self.dlg.dir_edit.setText(str(self.root / "missing"))
        with mock.patch.object(QMessageBox, "warning") as warn:
            self.dlg._validate_and_accept()
        warn.assert_called_once()
        self.assertEqual(self.dlg.result(), 0)


class TestMainWindowWorkflow(ArgusCase):
    def setUp(self):
        super().setUp()
        get_app()
        self.log_path = str(self.state / "argus.log")
        self.settings_path = str(self.state / "gui.ini")
        self.settings = QSettings(self.settings_path, QSettings.IniFormat)
        self.win = ArgusMainWindow(
            baseline_path=self.baseline,
            key_path=self.key,
            log_path=self.log_path,
            settings=self.settings,
        )
        self.addCleanup(self._cleanup_win)

    def _cleanup_win(self):
        if self.win is not None:
            self.win.close()
            self.win.deleteLater()
            self.win = None
        get_app().processEvents()

    def test_initial_state_without_baseline(self):
        self.assertEqual(self.win.app_title.text(), "ARGUS")
        self.assertTrue(self.win.app_title.font().bold())
        self.assertFalse(hasattr(self.win, "status_pill"))
        self.assertIsNone(self.win.findChild(QStatusBar))
        self.assertEqual(self.win.init_btn.text(), "New Baseline")
        self.assertEqual(self.win.init_btn.objectName(), "initButton")
        self.assertFalse(self.win.init_btn.icon().isNull())
        self.assertEqual(self.win.update_btn.objectName(), "updateButton")
        self.assertFalse(self.win.update_btn.icon().isNull())
        self.assertEqual(self.win.check_btn.objectName(), "primaryButton")
        self.assertFalse(self.win.check_btn.icon().isNull())
        for btn in (self.win.base_browse_btn, self.win.key_browse_btn, self.win.log_browse_btn):
            self.assertEqual(btn.text(), "")
            self.assertFalse(btn.icon().isNull())
        self.assertIn("No Baseline Loaded", self.win.changes_view.banner_title.text())
        self.assertEqual(self.win.info_root.text(), "—")
        self.assertEqual(self.win.changes_view.search_edit.placeholderText(), "Search path or detail")
        self.assertEqual(self.win.log_view.search_edit.placeholderText(), "Search audit log entries")
        self.assertEqual(self.win.info_entries.font().weight(), self.win.info_root.font().weight())

    def test_sidebar_headers_are_single_line_and_left_aligned(self):
        from PySide6.QtWidgets import QLabel
        self.win.show()
        get_app().processEvents()
        headers = [l for l in self.win.findChildren(QLabel) if l.objectName() == "sectionHeader"]
        subheaders = [l for l in self.win.findChildren(QLabel)
                      if l.objectName() == "fieldLabel" and l.text() in ("Tracked Entries", "Baseline")]
        self.assertEqual(len(headers), 2)
        self.assertEqual(len(subheaders), 2)
        for h, sub in zip(headers, subheaders):
            self.assertFalse(h.wordWrap())
            self.assertEqual(h.x(), sub.x())
            self.assertLessEqual(h.height(), 32)

    def test_init_check_detect_and_update_workflow(self):
        self.write("a.txt", "one\n")
        self.win.start_init(str(self.tree), self.baseline, self.key, ["*.log"])
        wait_for_window(self.win)

        self.assertIn("Baseline Created", self.win.changes_view.banner_title.text())
        self.assertEqual(self.win.info_entries.text(), "2")

        self.win.start_check()
        wait_for_window(self.win)
        self.assertIn("No Changes Detected", self.win.changes_view.banner_title.text())

        self.write("a.txt", "two\n")
        self.write("new.txt", "added\n")
        self.write("ignored.log", "noise\n")
        self.win.start_check()
        wait_for_window(self.win)

        self.assertIn("Integrity Changes Detected", self.win.changes_view.banner_title.text())
        self.assertEqual(self.win.changes_view.table.rowCount(), 2)

        # declining confirmation keeps baseline unchanged
        before_decline = self.baseline_bytes()
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.No):
            self.win.start_update(skip_confirm=False)
            wait_for_window(self.win)
        self.assertEqual(self.baseline_bytes(), before_decline)
        self.assertIn("update finished with exit code 1", Path(self.log_path).read_text(encoding="utf-8"))

        # accepting confirmation updates baseline and clears subsequent check
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            self.win.start_update(skip_confirm=False)
            wait_for_window(self.win)
        self.assertIn("Baseline Updated", self.win.changes_view.banner_title.text())
        self.assertEqual(self.win.info_entries.text(), "3")

        self.win.start_check()
        wait_for_window(self.win)
        self.assertIn("No Changes Detected", self.win.changes_view.banner_title.text())

        log_text = Path(self.log_path).read_text(encoding="utf-8")
        self.assertIn("init started", log_text)
        self.assertIn("Baseline UPDATED", log_text)

    def test_tampered_baseline_triggers_alert(self):
        self.write("a.txt")
        self.win.start_init(str(self.tree), self.baseline, self.key)
        wait_for_window(self.win)

        self.tamper(lambda d: d["payload"]["files"].clear())
        self.win.inspect_baseline()
        self.assertIn("Tamper", self.win.changes_view.banner_title.text())

        self.win.start_check()
        wait_for_window(self.win)
        self.assertIn("ALERT", self.win.changes_view.banner_title.text())
        self.assertIn("UTC CRITICAL ALERT:", Path(self.log_path).read_text(encoding="utf-8"))

    def test_loose_key_permissions_show_warning(self):
        self.write("a.txt")
        self.win.start_init(str(self.tree), self.baseline, self.key)
        wait_for_window(self.win)

        os.chmod(self.key, 0o644)
        self.win.inspect_baseline()
        self.assertIn("WARNING:", self.win.info_key_warning.text())

    def test_log_file_and_dynamic_files_inside_tree_are_not_reported(self):
        inside_log = str(self.tree / "argus.log")
        self.win.log_edit.setText(inside_log)
        self.write("a.txt", "safe\n")
        self.write("debug.tmp", "tmp\n")
        self.write("__pycache__/x.pyc", b"pyc")
        self.win.start_init(str(self.tree), self.baseline, self.key)
        wait_for_window(self.win)

        self.write("new.log", "noise\n")
        self.write(".cache/data", "cached\n")
        self.win.start_check()
        wait_for_window(self.win)
        self.assertIn("No Changes Detected", self.win.changes_view.banner_title.text())

    def test_toggle_light_and_dark_themes(self):
        self.assertEqual(self.win.theme_name, "dark")
        self.assertEqual(self.win.theme_btn.text(), "Dark")
        self.assertFalse(self.win.theme_btn.icon().isNull())
        self.assertIsNotNone(self.win.theme_btn.menu())
        self.assertEqual(self.win.theme_menu.objectName(), "themeMenu")
        self.assertFalse(QApplication.isEffectEnabled(Qt.UI_FadeMenu))
        self.assertFalse(QApplication.isEffectEnabled(Qt.UI_AnimateMenu))
        self.assertTrue(self.win.theme_menu.testAttribute(Qt.WA_TranslucentBackground))
        self.assertEqual(
            [a.text() for a in self.win.theme_btn.menu().actions()],
            ["Light", "Dark", "System Default"],
        )
        self.assertFalse(self.win.light_theme_action.icon().isNull())
        self.assertFalse(self.win.dark_theme_action.icon().isNull())
        self.assertFalse(self.win.system_theme_action.icon().isNull())
        self.assertEqual(self.win.header_divider.objectName(), "headerDivider")
        self.assertEqual(self.win.header_divider.width(), 1)
        self.assertIn("QMenu#themeMenu::icon", get_app().styleSheet())
        self.win.show()
        get_app().processEvents()
        self.assertLess(self.win.init_btn.x(), self.win.update_btn.x())
        self.assertLess(self.win.update_btn.x(), self.win.check_btn.x())
        self.assertLess(self.win.check_btn.x(), self.win.header_divider.x())
        self.assertLess(self.win.header_divider.x(), self.win.theme_btn.x())

        self.write("a.txt", "one\n")
        self.win.start_init(str(self.tree), self.baseline, self.key)
        wait_for_window(self.win)
        self.write("a.txt", "two\n")
        self.win.start_check()
        wait_for_window(self.win)

        self.win.light_theme_action.trigger()
        self.assertEqual(self.win.theme_name, "light")
        self.assertEqual(self.win.theme_btn.text(), "Light")
        self.assertFalse(self.win.theme_btn.icon().isNull())
        self.assertTrue(self.win.light_theme_action.isChecked())
        self.assertIn("#f4f4f5", get_app().styleSheet())
        self.assertIn("#dcfce7", get_app().styleSheet())
        self.assertIn("#b91c1c", self.win.changes_view.banner_title.styleSheet())
        self.assertEqual(
            self.win.theme_menu.palette().color(self.win.theme_menu.backgroundRole()).name(),
            "#ffffff",
        )
        self.win.theme_menu.show()
        get_app().processEvents()
        self.assertEqual(self.win.theme_menu.grab().toImage().pixelColor(0, 0).alpha(), 0)
        self.win.theme_menu.hide()

        self.win.dark_theme_action.trigger()
        self.assertEqual(self.win.theme_name, "dark")
        self.assertEqual(self.win.theme_mode, "dark")
        self.assertEqual(self.win.theme_btn.text(), "Dark")
        self.assertFalse(self.win.theme_btn.icon().isNull())
        self.assertTrue(self.win.dark_theme_action.isChecked())
        self.assertIn("#121214", get_app().styleSheet())
        self.assertIn("#132a1d", get_app().styleSheet())
        self.assertEqual(
            self.win.theme_menu.palette().color(self.win.theme_menu.backgroundRole()).name(),
            "#1e1e22",
        )

        with mock.patch("argus.gui.theme.detect_system_theme", return_value="light"):
            self.win.system_theme_action.trigger()
            self.assertEqual(self.win.theme_mode, "system")
            self.assertEqual(self.win.theme_name, "light")
            self.assertEqual(self.win.theme_btn.text(), "System")
            self.assertFalse(self.win.theme_btn.icon().isNull())
            self.assertTrue(self.win.system_theme_action.isChecked())
            self.assertIn("#f4f4f5", get_app().styleSheet())

        with mock.patch("argus.gui.theme.detect_system_theme", return_value="dark"):
            self.win._on_system_color_scheme_changed()
            self.assertEqual(self.win.theme_mode, "system")
            self.assertEqual(self.win.theme_name, "dark")
            self.assertEqual(self.win.theme_btn.text(), "System")
            self.assertIn("#121214", get_app().styleSheet())

    def _reopen_window(self):
        self.win.close()
        self.win.deleteLater()
        get_app().processEvents()
        reloaded = QSettings(self.settings_path, QSettings.IniFormat)
        self.win = ArgusMainWindow(
            baseline_path=self.baseline,
            key_path=self.key,
            log_path=self.log_path,
            settings=reloaded,
        )
        self.win.show()
        get_app().processEvents()

    def test_window_remembers_fullscreen_maximized_and_windowed_modes(self):
        # Fresh launch starts in windowed mode
        self.win.show()
        get_app().processEvents()
        self.assertFalse(self.win.isFullScreen())
        self.assertFalse(self.win.isMaximized())

        # Fullscreen persists across restarts
        self.win.showFullScreen()
        get_app().processEvents()
        self._reopen_window()
        self.assertTrue(self.win.isFullScreen())

        # Maximized persists across restarts
        self.win.showNormal()
        self.win.showMaximized()
        get_app().processEvents()
        self._reopen_window()
        self.assertTrue(self.win.isMaximized())
        self.assertFalse(self.win.isFullScreen())

        # Returning to windowed mode persists windowed state and size
        self.win.showNormal()
        self.win.resize(900, 640)
        get_app().processEvents()
        self._reopen_window()
        self.assertFalse(self.win.isFullScreen())
        self.assertFalse(self.win.isMaximized())
        self.assertEqual((self.win.width(), self.win.height()), (900, 640))

    def test_toggle_fullscreen_shortcut_helper(self):
        self.win.show()
        get_app().processEvents()
        self.assertFalse(self.win.isFullScreen())
        self.win.toggle_fullscreen()
        get_app().processEvents()
        self.assertTrue(self.win.isFullScreen())
        self.win.toggle_fullscreen()
        get_app().processEvents()
        self.assertFalse(self.win.isFullScreen())

    def test_windowed_layout_after_fullscreen_does_not_smush_controls(self):
        self.win.showFullScreen()
        get_app().processEvents()
        self.win.toggle_fullscreen()
        self.win.resize(900, 640)
        get_app().processEvents()

        # Brand scale remains full-sized while header controls stay unclipped and non-overlapping
        self.assertEqual(self.win.app_title.font().pointSize(), 25)
        self.assertEqual(self.win.app_subtitle.font().pointSize(), 11)
        brand_rect = self.win.app_subtitle.parentWidget().geometry()
        controls_rect = self.win.init_btn.parentWidget().geometry()
        self.assertFalse(brand_rect.intersects(controls_rect))
        control_widgets = [
            self.win.init_btn,
            self.win.update_btn,
            self.win.check_btn,
            self.win.header_divider,
            self.win.theme_btn,
        ]
        for left, right in zip(control_widgets, control_widgets[1:]):
            self.assertLessEqual(left.geometry().right(), right.geometry().left())
        for btn in (self.win.init_btn, self.win.update_btn, self.win.check_btn, self.win.theme_btn):
            self.assertGreaterEqual(btn.width(), btn.sizeHint().width() - 4)

        # Changes search bar keeps full width while filter chips wrap inside the pane
        self.assertGreaterEqual(self.win.changes_view.search_edit.width(), 400)
        for chip in self.win.changes_view._filter_buttons.values():
            self.assertLessEqual(
                chip.geometry().right(),
                self.win.changes_view.width(),
            )
            self.assertLess(
                self.win.changes_view.search_edit.geometry().bottom(),
                chip.geometry().top(),
            )

        # Audit log search bar is not crushed by long log file paths
        self.win.tabs.setCurrentIndex(1)
        get_app().processEvents()
        self.assertGreaterEqual(self.win.log_view.search_edit.width(), 180)
        self.assertGreaterEqual(
            self.win.log_view.path_label.geometry().top(),
            self.win.log_view.search_edit.geometry().bottom(),
        )

    def test_exclusions_more_link_expands_and_collapses(self):
        self.write("a.txt")
        self.win.start_init(str(self.tree), self.baseline, self.key)
        wait_for_window(self.win)
        self.win.show()
        get_app().processEvents()

        self.assertTrue(self.win.exclusions_toggle_btn.isVisible())
        self.assertRegex(self.win.exclusions_toggle_btn.text(), r"^\+\d+ more$")
        self.assertNotIn("more)", self.win.info_exclusions.text())
        self.assertNotIn("Thumbs.db", self.win.info_exclusions.text())

        self.win.exclusions_toggle_btn.click()
        self.assertIn("Thumbs.db", self.win.info_exclusions.text())
        self.assertEqual(self.win.exclusions_toggle_btn.text(), "Show less")

        self.win.exclusions_toggle_btn.click()
        self.assertNotIn("Thumbs.db", self.win.info_exclusions.text())
        self.assertRegex(self.win.exclusions_toggle_btn.text(), r"^\+\d+ more$")
