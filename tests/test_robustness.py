"""Tests for hostile inputs, in-process failures, and real filesystem permissions."""

import json
import os
import unittest
from pathlib import Path
from unittest import mock

from argus import baseline, keys, scanner
from argus.formatting import safe
from tests.helpers import IS_ROOT, ArgusCase, run_main


class TestCLIRobustness(ArgusCase):
    def test_newline_in_file_name_cannot_forge_report_lines(self):
        self.write("a.txt")
        self.init()
        self.write("x\nDeleted: /etc/shadow\nNo changes detected.")
        r = self.check()
        self.assertEqual(r.code, 1)
        for l in r.out.splitlines():
            if l:
                self.assertTrue(l.startswith(("Scanning", "Exclusions: ", "Added: ", "Summary: ")), repr(l))

    def test_terminal_escape_sequences_in_names_are_neutralised(self):
        self.init()
        self.write("red\x1b[31mALERT\x1b[0m")
        r = self.check()
        self.assertNotIn("\x1b", r.out)

    def test_carriage_return_in_name_cannot_overwrite_the_line(self):
        self.init()
        self.write("a\rNo changes detected.")
        self.assertNotIn("\r", self.check().out)

    def test_unicode_file_names(self):
        self.write("ফাইল.txt", "one")
        self.write("日本語/ファイル.txt", "two")
        self.init()
        (self.tree / "ফাইল.txt").write_text("changed")
        r = self.check()
        self.assertEqual(r.code, 1)
        self.assertIn("ফাইল.txt", r.out)

    def test_undecodable_file_names(self):
        raw = os.fsencode(str(self.tree)) + b"/bad\xffname"
        try:
            with open(raw, "w") as f:
                f.write("one")
        except OSError:
            self.skipTest("file system does not allow undecodable names")
        self.init()
        self.assertEqual(self.check().code, 0)
        with open(raw, "w") as f:
            f.write("two")
        r = self.check()
        self.assertEqual(r.code, 1)
        self.assertNotIn("Unexpected error", r.out)

    def test_awkward_but_ordinary_names(self):
        for name in ("with space", "-leading-dash", ".hidden", "semi;colon", "dollar$var", "back`tick",
                     "star*", "question?", "[brackets]", "a" * 200):
            self.write(name)
        self.init()
        self.assertEqual(self.check().code, 0)
        (self.tree / "star*").write_text("changed")
        self.assertIn(self.line("Modified", "star*"), self.check().out)

    def test_many_files(self):
        for i in range(500):
            self.write(f"d{i % 25}/file{i}.txt", f"content {i}\n")
        self.init()
        self.assertEqual(self.check().code, 0)
        (self.tree / "d3" / "file3.txt").write_text("changed")
        self.assertEqual(self.check().code, 1)

    def test_large_file(self):
        self.write("big.bin", os.urandom(6 * 1024 * 1024))
        self.init()
        self.assertEqual(self.check().code, 0)
        with open(self.tree / "big.bin", "r+b") as f:
            f.seek(5 * 1024 * 1024)
            f.write(b"X")
        self.assertEqual(self.check().code, 1)

    def test_deeply_nested_tree(self):
        rel = "/".join(f"d{i}" for i in range(40)) + "/leaf.txt"
        self.write(rel)
        self.init()
        self.assertEqual(self.check().code, 0)

    def test_special_files_are_ignored_without_hanging(self):
        os.mkfifo(self.tree / "pipe")
        self.write("a.txt")
        self.init()
        self.assertEqual(self.check().code, 0)

    def test_symlink_loops_do_not_hang(self):
        (self.tree / "a").symlink_to("b")
        (self.tree / "b").symlink_to("a")
        (self.tree / "up").symlink_to("..")
        self.init()
        self.assertEqual(self.check().code, 0)

    def test_symlink_to_outside_file_is_not_followed(self):
        outside = self.root / "outside.txt"
        outside.write_text("one")
        (self.tree / "link").symlink_to(outside)
        self.init()
        outside.write_text("two")
        self.assertEqual(self.check().code, 0)

    def test_file_with_no_read_permission_of_group_or_others(self):
        path = self.write("private.txt")
        os.chmod(path, 0o600)
        self.init()
        self.assertEqual(self.check().code, 0)


class TestInProcessFailures(ArgusCase):
    def flags_for_main(self):
        return list(self.flags)

    def test_unexpected_exception_exits_two_not_one(self):
        self.write("a.txt")
        self.init()
        with mock.patch.object(scanner, "scan", side_effect=ZeroDivisionError("boom")):
            r = run_main(["check"] + self.flags_for_main())
        self.assertEqual(r.code, 2)
        self.assertIn("Unexpected error (ZeroDivisionError)", r.out)

    def test_keyboard_interrupt_exits_two(self):
        self.init()
        with mock.patch.object(scanner, "scan", side_effect=KeyboardInterrupt):
            r = run_main(["check"] + self.flags_for_main())
        self.assertEqual(r.code, 2)

    def test_malformed_but_signed_baseline_cannot_cause_a_crash_exit_one(self):
        self.init()
        key = keys.load_key(self.key)
        payload = {"version": 2, "root": str(self.tree), "exclude": [], "files": {"x": {"type": "file"}}}
        Path(self.baseline).write_text(json.dumps({"hmac": baseline.sign(payload, key), "payload": payload}))
        r = run_main(["check"] + self.flags_for_main())
        self.assertEqual(r.code, 2)

    def test_unwritable_baseline_directory_is_an_error_not_a_crash(self):
        self.write("a.txt")
        flags = ["--baseline", str(self.root / "no-such-dir" / "b.json"), "--key", self.key]
        r = run_main(["init", str(self.tree)] + flags)
        self.assertEqual(r.code, 2)

    def make_flaky(self):
        real = scanner.make_record

        def flaky(path):
            if str(path).endswith("locked.txt"):
                raise PermissionError(13, "Permission denied")
            return real(path)

        return mock.patch.object(scanner, "make_record", flaky)

    def test_unreadable_file_during_init_is_warned_about(self):
        self.write("ok.txt")
        self.write("locked.txt")
        with self.make_flaky():
            r = run_main(["init", str(self.tree)] + self.flags)
        self.assertEqual(r.code, 2)
        self.assertIn("WARNING: could not read", r.out)
        payload = json.loads(Path(self.baseline).read_text())["payload"]
        self.assertFalse([p for p in payload["files"] if p.endswith("locked.txt")])

    def test_unreadable_file_is_reported_not_called_deleted(self):
        self.write("ok.txt")
        self.write("locked.txt")
        self.init()
        with self.make_flaky():
            r = run_main(["check"] + self.flags)
        self.assertEqual(r.code, 2)
        self.assertIn("Unreadable: " + safe(self.tree / "locked.txt"), r.out)
        self.assertNotIn("Deleted", r.out)
        self.assertIn("could not be verified", r.out)

    def test_real_change_outranks_unreadable_in_exit_code(self):
        self.write("ok.txt")
        self.write("locked.txt")
        self.init()
        (self.tree / "ok.txt").write_text("changed")
        with self.make_flaky():
            r = run_main(["check"] + self.flags)
        self.assertEqual(r.code, 1)
        self.assertIn("Modified", r.out)
        self.assertIn("Unreadable", r.out)

    def test_update_keeps_the_old_record_of_unreadable_files(self):
        self.write("ok.txt")
        self.write("locked.txt")
        self.init()
        (self.tree / "ok.txt").write_text("changed")
        with self.make_flaky():
            r = run_main(["update", "--yes"] + self.flags)
        self.assertEqual(r.code, 2)
        payload = json.loads(Path(self.baseline).read_text())["payload"]
        self.assertIn(str(self.tree / "locked.txt"), payload["files"])
        self.assertEqual(self.check().code, 0)

    def test_update_with_only_unreadable_files_saves_nothing(self):
        self.write("locked.txt")
        self.init()
        before = self.baseline_bytes()
        with self.make_flaky():
            r = run_main(["update", "--yes"] + self.flags)
        self.assertEqual(r.code, 2)
        self.assertIn("No changes to accept", r.out)
        self.assertEqual(self.baseline_bytes(), before)

    def test_update_prompt_through_main(self):
        self.write("a.txt")
        self.init()
        (self.tree / "a.txt").write_text("changed")
        r = run_main(["update"] + self.flags, answer="n")
        self.assertEqual(r.code, 1)
        r = run_main(["update"] + self.flags, answer="y")
        self.assertEqual(r.code, 0)


@unittest.skipIf(IS_ROOT, "root ignores file permissions, run these as a normal user")
class TestRealPermissions(ArgusCase):
    def test_init_warns_and_exits_two(self):
        self.write("ok.txt")
        secret = self.write("secret.txt")
        self.lock(secret)
        r = self.argus("init", str(self.tree), *self.flags)
        self.assertEqual(r.code, 2)
        self.assertIn("WARNING: could not read", r.out)

    def test_file_that_becomes_unreadable_is_not_called_deleted(self):
        self.write("ok.txt")
        secret = self.write("secret.txt")
        self.init()
        self.lock(secret)
        r = self.check()
        self.assertEqual(r.code, 2)
        self.assertIn("Unreadable", r.out)
        self.assertNotIn("Deleted", r.out)

    def test_directory_that_becomes_unreadable(self):
        self.write("locked/inner.txt")
        self.write("ok.txt")
        self.init()
        self.lock(self.tree / "locked")
        r = self.check()
        self.assertEqual(r.code, 2)
        self.assertIn("Unreadable: " + safe(self.tree / "locked"), r.out)
        self.assertNotIn("Deleted", r.out)

    def test_update_keeps_records_of_files_it_cannot_read(self):
        self.write("ok.txt")
        secret = self.write("secret.txt")
        self.init()
        self.lock(secret)
        (self.tree / "ok.txt").write_text("changed")
        self.assertEqual(self.update("--yes").code, 2)
        payload = json.loads(Path(self.baseline).read_text())["payload"]
        self.assertIn(str(secret), payload["files"])

    def test_unwritable_baseline_directory(self):
        self.write("a.txt")
        self.init()
        self.lock(self.state)
        (self.tree / "a.txt").write_text("changed")
        r = self.argus("update", "--yes", *self.flags)
        self.assertEqual(r.code, 2)

    def test_unreadable_baseline_file(self):
        self.init()
        self.lock(Path(self.baseline))
        self.assertEqual(self.check().code, 2)
