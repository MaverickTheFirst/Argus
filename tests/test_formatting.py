"""Tests for display formatting and escaping helpers."""

import unittest
from pathlib import Path

from argus.formatting import fmt, safe


class TestFormatting(unittest.TestCase):
    def test_fmt_mode_is_octal(self):
        self.assertEqual(fmt("mode", 0o644), "0644")
        self.assertEqual(fmt("mode", 0o4755), "4755")
        self.assertEqual(fmt("mode", 0o7), "0007")
        self.assertEqual(fmt("mode", 0o777), "0777")

    def test_fmt_other_fields_are_plain(self):
        self.assertEqual(fmt("uid", 1000), "1000")
        self.assertEqual(fmt("gid", 0), "0")

    def test_safe_escapes_newlines(self):
        out = safe("evil\nDeleted: /etc/passwd")
        self.assertNotIn("\n", out)

    def test_safe_escapes_terminal_escape_sequences(self):
        out = safe("red\x1b[31mtext")
        self.assertNotIn("\x1b", out)

    def test_safe_escapes_carriage_return_and_tab(self):
        out = safe("a\rb\tc")
        self.assertNotIn("\r", out)
        self.assertNotIn("\t", out)

    def test_safe_keeps_normal_unicode_readable(self):
        self.assertIn("ফাইল", safe("ফাইল.txt"))

    def test_safe_handles_undecodable_bytes(self):
        out = safe("bad\udcffname")
        self.assertTrue(out.isascii())

    def test_safe_handles_quotes(self):
        self.assertIn("it's", safe("it's").replace("\\'", "'"))

    def test_safe_accepts_paths(self):
        self.assertEqual(safe(Path("/a/b")), "'/a/b'")
