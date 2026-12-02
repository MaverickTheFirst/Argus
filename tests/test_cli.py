"""Tests for CLI commands, exclusions, and update workflow."""

import json
import os
import shutil
import stat
from pathlib import Path

from argus.formatting import safe
from tests.helpers import ArgusCase


class TestCLIBasics(ArgusCase):
    def test_init_creates_private_baseline_and_key(self):
        self.write("a.txt")
        r = self.init()
        self.assertIn("Baseline created", r.out)
        self.assertEqual(stat.S_IMODE(os.stat(self.key).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.baseline).st_mode), 0o600)

    def test_clean_check(self):
        self.write("a.txt")
        self.init()
        r = self.check()
        self.assertEqual(r.code, 0)
        self.assertIn("No changes detected.", r.out)

    def test_check_shows_root_every_time(self):
        self.init()
        self.assertIn("Scanning " + safe(self.tree), self.check().out)

    def test_repeated_checks_are_identical(self):
        self.write("a.txt")
        self.init()
        self.assertEqual(self.check(), self.check())

    def test_init_twice_is_refused_and_changes_nothing(self):
        self.write("a.txt")
        self.init()
        before = self.baseline_bytes()
        r = self.argus("init", str(self.tree), *self.flags)
        self.assertEqual(r.code, 2)
        self.assertIn("already exists", r.out)
        self.assertEqual(self.baseline_bytes(), before)

    def test_init_on_missing_directory(self):
        r = self.argus("init", str(self.root / "nope"), *self.flags)
        self.assertEqual(r.code, 2)
        self.assertFalse(os.path.exists(self.key), "no key should be created for a bad directory")
        self.assertFalse(os.path.exists(self.baseline))

    def test_init_on_a_file_instead_of_directory(self):
        path = self.write("plain.txt")
        self.assertEqual(self.argus("init", str(path), *self.flags).code, 2)

    def test_check_without_baseline(self):
        self.init()
        os.unlink(self.baseline)
        r = self.check()
        self.assertEqual(r.code, 2)
        self.assertIn("Run 'init' first", r.out)

    def test_check_without_key(self):
        self.init()
        os.unlink(self.key)
        r = self.check()
        self.assertEqual(r.code, 2)
        self.assertIn("not found", r.out)

    def test_update_without_baseline(self):
        self.assertEqual(self.update("--yes").code, 2)

    def test_no_command_and_unknown_command(self):
        self.assertEqual(self.argus().code, 2)
        self.assertEqual(self.argus("explode").code, 2)

    def test_help_exits_zero(self):
        for args in (["--help"], ["init", "--help"], ["check", "--help"], ["update", "--help"], ["gui", "--help"]):
            with self.subTest(args=args):
                self.assertEqual(self.argus(*args).code, 0)

    def test_init_reuses_existing_key(self):
        self.write("a.txt")
        self.init()
        key_before = Path(self.key).read_bytes()
        os.unlink(self.baseline)
        r = self.init()
        self.assertIn("Using existing key", r.out)
        self.assertEqual(Path(self.key).read_bytes(), key_before)

    def test_same_tree_and_key_give_identical_signed_baselines(self):
        self.write("a.txt")
        self.write("sub/b.txt")
        self.init()
        second = str(self.state / "second.json")
        self.assertEqual(self.argus("init", str(self.tree), "--baseline", second, "--key", self.key).code, 0)
        self.assertEqual(Path(second).read_bytes(), self.baseline_bytes())

    def test_default_file_names_in_current_directory(self):
        self.write("a.txt")
        self.assertEqual(self.argus("init", str(self.tree)).code, 0)
        self.assertTrue((self.root / "baseline.json").exists())
        self.assertTrue((self.root / "argus.key").exists())
        self.assertEqual(self.argus("check").code, 0)

    def test_check_from_a_different_working_directory(self):
        self.write("a.txt")
        self.init()
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        self.assertEqual(self.argus("check", *self.flags, cwd=elsewhere).code, 0)

    def test_root_given_through_a_symlink_is_resolved(self):
        self.write("a.txt")
        link = self.root / "treelink"
        link.symlink_to(self.tree)
        self.assertEqual(self.argus("init", str(link), *self.flags).code, 0)
        self.assertIn(str(self.tree), self.check().out)
        self.assertEqual(self.check().code, 0)

    def test_empty_tree(self):
        self.init()
        self.assertEqual(self.check().code, 0)

    def test_tree_with_only_directories(self):
        (self.tree / "a" / "b").mkdir(parents=True)
        self.init()
        self.assertEqual(self.check().code, 0)
        (self.tree / "a" / "b").rmdir()
        r = self.check()
        self.assertEqual(r.code, 1)
        self.assertIn(self.line("Deleted", "a/b"), r.out)


class TestCLIExclusions(ArgusCase):
    def test_excluded_names_are_ignored_for_all_change_types(self):
        self.write("keep.txt")
        self.write("noise.log")
        self.write(".git/config")
        self.init("--exclude", "*.log", "--exclude", ".git")
        (self.tree / "noise.log").write_text("changed")
        (self.tree / ".git" / "config").write_text("changed")
        self.write("new.log")
        self.write(".git/HEAD")
        os.unlink(self.tree / "noise.log")
        self.assertEqual(self.check().code, 0)

    def test_exclusions_are_printed_on_every_check(self):
        self.init("--no-default-excludes", "--exclude", "*.log", "--exclude", ".git")
        self.assertIn("Exclusions: '*.log', '.git'", self.check().out)

    def test_no_exclusion_line_when_none_given_and_defaults_disabled(self):
        self.init("--no-default-excludes")
        self.assertNotIn("Exclusions", self.check().out)

    def test_default_exclusions_skip_logs_temp_and_caches(self):
        self.write("keep.txt", "safe\n")
        self.write("app.log", "initial\n")
        self.write("work.tmp", "tmp\n")
        self.write(".cache/index.bin", "cached\n")
        self.write("__pycache__/mod.cpython-314.pyc", b"pyc")
        self.init()
        self.write("app.log", "rotated\n")
        self.write("new.swp", "swap\n")
        self.write(".pytest_cache/v/cache/lastfailed", "{}")
        self.assertEqual(self.check().code, 0)

    def test_no_default_excludes_tracks_dynamic_extensions(self):
        self.write("keep.txt", "safe\n")
        self.init("--no-default-excludes")
        self.write("tracked.tmp", "hello\n")
        self.assertEqual(self.check().code, 1)

    def test_check_does_not_need_exclusions_repeated(self):
        self.write("noise.log")
        self.init("--exclude", "*.log")
        (self.tree / "noise.log").write_text("changed")
        self.assertEqual(self.check().code, 0)

    def test_non_excluded_files_still_detected(self):
        self.write("a.txt")
        self.write("n.log")
        self.init("--exclude", "*.log")
        (self.tree / "a.txt").write_text("changed")
        self.assertEqual(self.check().code, 1)

    def test_update_keeps_stored_exclusions(self):
        self.write("a.txt")
        self.init("--no-default-excludes", "--exclude", "*.log")
        self.write("a.log")
        (self.tree / "a.txt").write_text("changed")
        self.update("--yes")
        payload = json.loads(Path(self.baseline).read_text())["payload"]
        self.assertEqual(payload["exclude"], ["*.log"])
        self.assertFalse([p for p in payload["files"] if p.endswith(".log")])

    def test_exclusion_patterns_with_spaces_and_unicode(self):
        self.write("my file.tmp")
        self.write("ফাইল.bak")
        self.init("--exclude", "*.tmp", "--exclude", "*.bak")
        (self.tree / "my file.tmp").write_text("x")
        (self.tree / "ফাইল.bak").write_text("x")
        self.assertEqual(self.check().code, 0)

    def test_baseline_file_inside_the_tree_is_not_reported(self):
        self.write("a.txt")
        inside = str(self.tree / "baseline.json")
        flags = ["--baseline", inside, "--key", self.key]
        self.assertEqual(self.argus("init", str(self.tree), *flags).code, 0)
        self.assertEqual(self.argus("check", *flags).code, 0)
        (self.tree / "a.txt").write_text("changed")
        self.assertEqual(self.argus("update", "--yes", *flags).code, 0)
        self.assertEqual(self.argus("check", *flags).code, 0)

    def test_key_file_inside_the_tree_is_not_reported(self):
        self.write("a.txt")
        flags = ["--baseline", self.baseline, "--key", str(self.tree / "argus.key")]
        self.assertEqual(self.argus("init", str(self.tree), *flags).code, 0)
        self.assertEqual(self.argus("check", *flags).code, 0)

    def test_log_file_inside_the_tree_is_not_reported_even_without_default_excludes(self):
        self.write("a.txt")
        flags = ["--baseline", self.baseline, "--key", self.key, "--log", str(self.tree / "audit.txt")]
        self.assertEqual(self.argus("init", str(self.tree), "--no-default-excludes", *flags).code, 0)
        self.assertEqual(self.argus("check", *flags).code, 0)


class TestCLIUpdate(ArgusCase):
    def setUp(self):
        super().setUp()
        self.write("a.txt")
        self.init()
        (self.tree / "a.txt").write_text("changed\n")

    def test_declining_leaves_baseline_untouched(self):
        before = self.baseline_bytes()
        for answer in ("n\n", "N\n", "\n", "no\n", "maybe\n", "yy\n", " \n"):
            with self.subTest(answer=answer):
                r = self.update(input=answer)
                self.assertEqual(r.code, 1)
                self.assertIn("Aborted", r.out)
                self.assertEqual(self.baseline_bytes(), before)

    def test_closed_input_counts_as_no(self):
        before = self.baseline_bytes()
        r = self.update(input="")
        self.assertEqual(r.code, 1)
        self.assertEqual(self.baseline_bytes(), before)

    def test_accepting_updates_the_baseline(self):
        for answer in ("y\n", "Y\n", "yes\n", "YES\n", "  y  \n"):
            with self.subTest(answer=answer):
                (self.tree / "a.txt").write_text(f"change {answer!r}\n")
                r = self.update(input=answer)
                self.assertEqual(r.code, 0, r.out)
                self.assertEqual(self.check().code, 0)

    def test_update_shows_the_differences_before_asking(self):
        r = self.update(input="n\n")
        self.assertLess(r.out.index("Modified"), r.out.index("Accept these changes"))

    def test_yes_flag_skips_the_question(self):
        r = self.update("--yes")
        self.assertEqual(r.code, 0)
        self.assertNotIn("Accept these changes", r.out)

    def test_nothing_to_accept(self):
        self.update("--yes")
        before = self.baseline_bytes()
        r = self.update()
        self.assertEqual(r.code, 0)
        self.assertIn("No changes to accept", r.out)
        self.assertEqual(self.baseline_bytes(), before)

    def test_update_refuses_a_tampered_baseline(self):
        self.tamper(lambda d: d["payload"]["exclude"].append("*"))
        before = self.baseline_bytes()
        r = self.update("--yes")
        self.assertEqual(r.code, 1)
        self.assertIn("ALERT", r.out)
        self.assertEqual(self.baseline_bytes(), before)

    def test_update_when_monitored_directory_is_gone(self):
        shutil.rmtree(self.tree)
        self.assertEqual(self.update("--yes").code, 2)

    def test_update_accepts_added_deleted_renamed_and_metadata(self):
        self.write("b.txt")
        os.unlink(self.tree / "a.txt")
        os.rename(self.tree / "b.txt", self.tree / "b2.txt")
        os.chmod(self.tree / "b2.txt", 0o600)
        self.assertEqual(self.update("--yes").code, 0)
        self.assertEqual(self.check().code, 0)
