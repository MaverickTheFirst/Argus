"""Tests for terminal change reporting."""

import io
import unittest
from contextlib import redirect_stdout

from argus.models import Changes
from argus.reporting import report_changes


class TestReport(unittest.TestCase):
    def report(self, modified, added, deleted, renamed, meta, unreadable):
        changes = Changes(modified, added, deleted, renamed, meta, unreadable)
        out = io.StringIO()
        with redirect_stdout(out):
            changed = report_changes(changes)
        return changed, out.getvalue()

    def test_no_changes_prints_nothing_and_returns_false(self):
        self.assertEqual(self.report([], [], [], [], {}, {}), (False, ""))

    def test_changes_print_lines_and_summary(self):
        changed, out = self.report(["/m"], ["/a"], ["/d"], [("/o", "/n")], {"/p": ["mode: 1 -> 2"]}, {})
        self.assertTrue(changed)
        for expected in ("Modified: '/m'", "Added: '/a'", "Deleted: '/d'", "Renamed: '/o' -> '/n'",
                         "Metadata: '/p'", "    mode: 1 -> 2"):
            self.assertIn(expected, out)
        self.assertIn("1 modified, 1 added, 1 deleted, 1 renamed, 1 metadata, 0 unreadable", out)

    def test_unreadable_alone_is_listed_but_not_a_change(self):
        changed, out = self.report([], [], [], [], {}, {"/x": "Permission denied"})
        self.assertFalse(changed)
        self.assertIn("Unreadable: '/x' (Permission denied)", out)

    def test_hostile_names_cannot_forge_lines(self):
        _, out = self.report([], ["/a\nDeleted: /etc/passwd"], [], [], {}, {})
        self.assertEqual([l for l in out.splitlines() if l.startswith("Deleted")], [])
