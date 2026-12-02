"""Tests for every change type detected through the CLI."""

import os
import shutil

from tests.helpers import ArgusCase


class TestCLIChanges(ArgusCase):
    def setUp(self):
        super().setUp()
        self.write("a.txt", "alpha\n")
        self.write("b.txt", "beta\n")
        self.write("sub/c.txt", "gamma\n")
        self.write("sub/d.txt", "delta\n")

    def only(self, r, *expected):
        lines = [l for l in r.out.splitlines() if l and not l.startswith(("Scanning", "Exclusions", "Summary"))]
        self.assertEqual(sorted(lines), sorted(expected), r.out)

    def test_modified(self):
        self.init()
        (self.tree / "a.txt").write_text("changed\n")
        r = self.check()
        self.assertEqual(r.code, 1)
        self.only(r, self.line("Modified", "a.txt"))
        self.assertIn("1 modified, 0 added, 0 deleted, 0 renamed, 0 metadata", self.summary(r))

    def test_appended_byte(self):
        self.init()
        with open(self.tree / "a.txt", "a") as f:
            f.write("x")
        self.only(self.check(), self.line("Modified", "a.txt"))

    def test_truncated_to_empty(self):
        self.init()
        (self.tree / "a.txt").write_text("")
        self.only(self.check(), self.line("Modified", "a.txt"))

    def test_same_size_change_with_original_timestamp_restored(self):
        self.init()
        path = self.tree / "a.txt"
        before = os.stat(path)
        path.write_text("ALPHA\n")
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        r = self.check()
        self.assertEqual(r.code, 1)
        self.only(r, self.line("Modified", "a.txt"))

    def test_touch_only_is_not_a_change(self):
        self.init()
        os.utime(self.tree / "a.txt", (1, 1))
        self.assertEqual(self.check().code, 0)

    def test_rewriting_identical_content_is_not_a_change(self):
        self.init()
        (self.tree / "a.txt").write_text("alpha\n")
        self.assertEqual(self.check().code, 0)

    def test_added_file(self):
        self.init()
        self.write("new.txt", "new\n")
        r = self.check()
        self.assertEqual(r.code, 1)
        self.only(r, self.line("Added", "new.txt"))

    def test_added_empty_file(self):
        self.init()
        self.write("empty", "")
        self.only(self.check(), self.line("Added", "empty"))

    def test_deleted_file(self):
        self.init()
        os.unlink(self.tree / "a.txt")
        r = self.check()
        self.assertEqual(r.code, 1)
        self.only(r, self.line("Deleted", "a.txt"))

    def test_every_file_deleted(self):
        self.init()
        for child in list(self.tree.iterdir()):
            shutil.rmtree(child) if child.is_dir() else child.unlink()
        r = self.check()
        self.assertEqual(r.code, 1)
        self.assertIn("5 deleted", self.summary(r))

    def test_renamed_file(self):
        self.init()
        os.rename(self.tree / "a.txt", self.tree / "a2.txt")
        self.only(self.check(), self.line("Renamed", "a.txt", "a2.txt"))

    def test_file_moved_into_subdirectory(self):
        self.init()
        os.rename(self.tree / "a.txt", self.tree / "sub" / "a.txt")
        self.only(self.check(), self.line("Renamed", "a.txt", "sub/a.txt"))

    def test_rename_plus_edit_is_added_and_deleted_not_renamed(self):
        self.init()
        os.rename(self.tree / "a.txt", self.tree / "a2.txt")
        with open(self.tree / "a2.txt", "a") as f:
            f.write("tampered\n")
        self.only(self.check(), self.line("Added", "a2.txt"), self.line("Deleted", "a.txt"))

    def test_rename_plus_chmod_shows_both(self):
        os.chmod(self.tree / "a.txt", 0o644)
        self.init()
        os.rename(self.tree / "a.txt", self.tree / "a2.txt")
        os.chmod(self.tree / "a2.txt", 0o600)
        out = self.check().out
        self.assertIn(self.line("Renamed", "a.txt", "a2.txt"), out)
        self.assertIn("mode: 0644 -> 0600", out)

    def test_swapping_two_files_reports_both_modified(self):
        self.init()
        a, b = self.tree / "a.txt", self.tree / "b.txt"
        tmp = self.tree / "tmp"
        os.rename(a, tmp)
        os.rename(b, a)
        os.rename(tmp, b)
        self.only(self.check(), self.line("Modified", "a.txt"), self.line("Modified", "b.txt"))

    def test_copying_a_file_is_an_addition_only(self):
        self.init()
        shutil.copy(self.tree / "a.txt", self.tree / "copy.txt")
        self.only(self.check(), self.line("Added", "copy.txt"))

    def test_deleting_one_of_two_identical_files(self):
        self.write("twin1", "same\n")
        self.write("twin2", "same\n")
        self.init()
        os.unlink(self.tree / "twin1")
        self.only(self.check(), self.line("Deleted", "twin1"))

    def test_identical_files_replaced_by_other_identical_files_are_not_guessed(self):
        self.write("e1", "")
        self.write("e2", "")
        self.init()
        os.unlink(self.tree / "e1")
        os.unlink(self.tree / "e2")
        self.write("e3", "")
        self.write("e4", "")
        out = self.check().out
        self.assertNotIn("Renamed", out)
        self.assertIn(self.line("Added", "e3"), out)
        self.assertIn(self.line("Deleted", "e1"), out)

    def test_chmod_is_a_metadata_change(self):
        os.chmod(self.tree / "a.txt", 0o644)
        self.init()
        os.chmod(self.tree / "a.txt", 0o666)
        r = self.check()
        self.assertEqual(r.code, 1)
        self.assertIn(self.line("Metadata", "a.txt"), r.out)
        self.assertIn("    mode: 0644 -> 0666", r.out)
        self.assertNotIn("Modified", r.out)

    def test_chmod_back_restores_clean_state(self):
        os.chmod(self.tree / "a.txt", 0o644)
        self.init()
        os.chmod(self.tree / "a.txt", 0o666)
        self.assertEqual(self.check().code, 1)
        os.chmod(self.tree / "a.txt", 0o644)
        self.assertEqual(self.check().code, 0)

    def test_setuid_bit_is_detected(self):
        os.chmod(self.tree / "a.txt", 0o644)
        self.init()
        os.chmod(self.tree / "a.txt", 0o4755)
        self.assertIn("mode: 0644 -> 4755", self.check().out)

    def test_new_empty_directory(self):
        self.init()
        (self.tree / "newdir").mkdir()
        self.only(self.check(), self.line("Added", "newdir"))

    def test_removed_directory_with_files(self):
        self.init()
        shutil.rmtree(self.tree / "sub")
        out = self.check().out
        for name in ("sub", "sub/c.txt", "sub/d.txt"):
            self.assertIn(self.line("Deleted", name), out)

    def test_directory_permission_change(self):
        os.chmod(self.tree / "sub", 0o755)
        self.init()
        os.chmod(self.tree / "sub", 0o700)
        r = self.check()
        self.assertIn(self.line("Metadata", "sub"), r.out)
        self.assertIn("mode: 0755 -> 0700", r.out)

    def test_renamed_directory_reports_files_as_renamed(self):
        self.init()
        os.rename(self.tree / "sub", self.tree / "sub2")
        self.only(
            self.check(),
            self.line("Renamed", "sub/c.txt", "sub2/c.txt"),
            self.line("Renamed", "sub/d.txt", "sub2/d.txt"),
            self.line("Added", "sub2"),
            self.line("Deleted", "sub"),
        )

    def test_new_symlink(self):
        self.init()
        (self.tree / "link").symlink_to("a.txt")
        self.only(self.check(), self.line("Added", "link"))

    def test_symlink_retargeted(self):
        (self.tree / "link").symlink_to("a.txt")
        self.init()
        os.unlink(self.tree / "link")
        (self.tree / "link").symlink_to("/etc/passwd")
        self.assertIn(self.line("Modified", "link"), self.check().out)

    def test_file_replaced_by_symlink_is_caught(self):
        self.init()
        os.unlink(self.tree / "b.txt")
        (self.tree / "b.txt").symlink_to("/etc/passwd")
        r = self.check()
        self.assertEqual(r.code, 1)
        self.assertIn(self.line("Modified", "b.txt"), r.out)

    def test_symlink_replaced_by_real_file_is_caught(self):
        (self.tree / "link").symlink_to("a.txt")
        self.init()
        os.unlink(self.tree / "link")
        self.write("link", "now a real file\n")
        self.assertIn(self.line("Modified", "link"), self.check().out)

    def test_file_replaced_by_directory(self):
        self.init()
        os.unlink(self.tree / "b.txt")
        (self.tree / "b.txt").mkdir()
        self.assertIn(self.line("Modified", "b.txt"), self.check().out)

    def test_directory_replaced_by_file(self):
        self.init()
        shutil.rmtree(self.tree / "sub")
        self.write("sub", "i am a file now\n")
        out = self.check().out
        self.assertIn(self.line("Modified", "sub"), out)
        self.assertIn(self.line("Deleted", "sub/c.txt"), out)

    def test_many_changes_at_once_are_all_counted(self):
        self.init()
        (self.tree / "a.txt").write_text("changed\n")
        os.unlink(self.tree / "b.txt")
        self.write("new.txt")
        os.rename(self.tree / "sub" / "c.txt", self.tree / "sub" / "c2.txt")
        os.chmod(self.tree / "sub" / "d.txt", 0o600)
        r = self.check()
        self.assertEqual(r.code, 1)
        self.assertIn("1 modified, 1 added, 1 deleted, 1 renamed, 1 metadata, 0 unreadable", self.summary(r))

    def test_after_update_the_new_state_is_clean(self):
        self.init()
        (self.tree / "a.txt").write_text("changed\n")
        self.assertEqual(self.update("--yes").code, 0)
        self.assertEqual(self.check().code, 0)

    def test_a_second_change_after_update_is_still_caught(self):
        self.init()
        (self.tree / "a.txt").write_text("v2\n")
        self.update("--yes")
        (self.tree / "a.txt").write_text("v3\n")
        self.assertEqual(self.check().code, 1)
