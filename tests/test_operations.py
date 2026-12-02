"""Tests for high-level core operations API (no printing, no prompts)."""

import io
import os
import shutil
from contextlib import redirect_stderr, redirect_stdout

from argus import baseline, operations
from argus.exceptions import ArgusError, BaselineExistsError, RootMissingError, TamperError
from argus.models import Changes
from tests.helpers import ArgusCase, rec


class TestOperations(ArgusCase):
    def test_changes_come_back_as_data(self):
        self.write("a.txt")
        operations.create_baseline(str(self.tree), self.baseline, self.key)
        self.write("a.txt", "tampered\n")

        payload, _ = operations.open_baseline(self.baseline, self.key)
        _, changes = operations.compare_to_baseline(payload, [self.baseline, self.key])

        self.assertTrue(changes.has_changes)
        self.assertEqual(len(changes.modified), 1)
        self.assertTrue(changes.modified[0].endswith("a.txt"))

    def test_clean_tree_has_no_changes(self):
        self.write("a.txt")
        operations.create_baseline(str(self.tree), self.baseline, self.key)
        payload, _ = operations.open_baseline(self.baseline, self.key)
        _, changes = operations.compare_to_baseline(payload, [self.baseline, self.key])
        self.assertFalse(changes.has_changes)

    def test_create_baseline_returns_an_init_result(self):
        self.write("a.txt")
        result = operations.create_baseline(str(self.tree), self.baseline, self.key, ["*.log"])
        self.assertEqual(result.entries, 2)  # the folder itself and a.txt
        self.assertEqual(result.unreadable, {})
        self.assertTrue(result.key_created)
        again = operations.create_baseline(str(self.tree), str(self.state / "second.json"), self.key)
        self.assertFalse(again.key_created)

    def test_create_baseline_refuses_to_overwrite(self):
        self.write("a.txt")
        operations.create_baseline(str(self.tree), self.baseline, self.key)
        before = self.baseline_bytes()
        with self.assertRaises(BaselineExistsError):
            operations.create_baseline(str(self.tree), self.baseline, self.key)
        self.assertEqual(self.baseline_bytes(), before)

    def test_create_baseline_rejects_a_missing_directory(self):
        with self.assertRaises(ArgusError):
            operations.create_baseline(str(self.root / "nope"), self.baseline, self.key)
        self.assertFalse(os.path.exists(self.key), "no key should be created for a failed init")

    def test_missing_monitored_directory_raises_root_missing(self):
        self.write("a.txt")
        operations.create_baseline(str(self.tree), self.baseline, self.key)
        payload, _ = operations.open_baseline(self.baseline, self.key)
        shutil.rmtree(self.tree)
        with self.assertRaises(RootMissingError):
            operations.compare_to_baseline(payload)
        self.assertTrue(issubclass(RootMissingError, ArgusError))

    def test_tampered_baseline_raises_tamper_error(self):
        self.write("a.txt")
        operations.create_baseline(str(self.tree), self.baseline, self.key)
        self.tamper(lambda d: d["payload"]["files"].clear())
        with self.assertRaises(TamperError):
            operations.open_baseline(self.baseline, self.key)

    def test_accept_changes_saves_the_new_state(self):
        self.write("a.txt")
        operations.create_baseline(str(self.tree), self.baseline, self.key)
        self.write("b.txt")
        payload, key = operations.open_baseline(self.baseline, self.key)
        new_scan, changes = operations.compare_to_baseline(payload, [self.baseline, self.key])
        operations.accept_changes(payload, new_scan, changes.unreadable, self.baseline, key)

        payload, _ = operations.open_baseline(self.baseline, self.key)
        _, changes = operations.compare_to_baseline(payload, [self.baseline, self.key])
        self.assertFalse(changes.has_changes)

    def test_accept_changes_keeps_old_records_of_unreadable_paths(self):
        key = b"k" * 32
        kept = str(self.tree / "secret")
        other = str(self.tree / "b")
        payload = {"root": str(self.tree), "exclude": [], "files": {kept: rec(sha="11")}}
        count = operations.accept_changes(payload, {other: rec()}, {kept: "denied"}, self.baseline, key)
        self.assertEqual(count, 2)
        self.assertEqual(set(baseline.load_baseline(self.baseline, key)["files"]), {kept, other})
        self.assertEqual(set(payload["files"]), {kept}, "the caller's data must not be modified")

    def test_the_core_never_prints(self):
        self.write("a.txt")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            operations.create_baseline(str(self.tree), self.baseline, self.key)
            self.write("b.txt")
            payload, key = operations.open_baseline(self.baseline, self.key)
            new_scan, changes = operations.compare_to_baseline(payload, [self.baseline, self.key])
            operations.accept_changes(payload, new_scan, changes.unreadable, self.baseline, key)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))

    def test_changes_defaults_are_independent_lists(self):
        a, b = Changes(), Changes()
        a.modified.append("/x")
        self.assertEqual(b.modified, [])
        self.assertFalse(b.has_changes)
