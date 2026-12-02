"""Tests for scan-to-baseline comparison logic and diff helpers."""

import copy
import unittest

from argus import compare
from tests.helpers import rec


class TestCompareHelpers(unittest.TestCase):
    def test_is_unreadable_exact_and_inside(self):
        self.assertTrue(compare.is_unreadable("/r/locked", {"/r/locked": "x"}))
        self.assertTrue(compare.is_unreadable("/r/locked/in/side", {"/r/locked": "x"}))

    def test_is_unreadable_does_not_match_name_prefixes(self):
        self.assertFalse(compare.is_unreadable("/r/bc", {"/r/b": "x"}))
        self.assertFalse(compare.is_unreadable("/r/b2/file", {"/r/b": "x"}))

    def test_is_unreadable_empty(self):
        self.assertFalse(compare.is_unreadable("/r/a", {}))

    def test_content_id_kinds(self):
        self.assertEqual(compare.content_id(rec("file", sha="ff")), "ff")
        self.assertEqual(compare.content_id(rec("symlink", target="x")), "symlink:x")
        self.assertEqual(compare.content_id(rec("dir")), "dir")

    def test_file_hash_never_equals_symlink_id(self):
        digest = "ab" * 32
        self.assertNotEqual(
            compare.content_id(rec("file", sha=digest)),
            compare.content_id(rec("symlink", target=digest)),
        )


class TestCompare(unittest.TestCase):
    def cmp(self, old, new, unreadable=()):
        return compare.compare_baseline(old, new, unreadable)

    def test_identical(self):
        old = {"/r/a": rec(), "/r": rec("dir")}
        self.assertEqual(self.cmp(old, copy.deepcopy(old)), ([], [], [], [], {}))

    def test_mtime_only_change_is_ignored(self):
        new = {"/r/a": rec()}
        new["/r/a"]["mtime"] = 999.0
        self.assertEqual(self.cmp({"/r/a": rec()}, new), ([], [], [], [], {}))

    def test_size_only_difference_is_ignored(self):
        new = {"/r/a": rec()}
        new["/r/a"]["size"] = 99
        self.assertEqual(self.cmp({"/r/a": rec()}, new), ([], [], [], [], {}))

    def test_content_change_is_modified(self):
        modified, added, deleted, renamed, meta = self.cmp({"/r/a": rec(sha="aa")}, {"/r/a": rec(sha="bb")})
        self.assertEqual((modified, added, deleted, renamed, meta), (["/r/a"], [], [], [], {}))

    def test_mode_change_is_metadata_only(self):
        modified, _, _, _, meta = self.cmp({"/r/a": rec()}, {"/r/a": rec(mode=0o666)})
        self.assertEqual(modified, [])
        self.assertEqual(meta, {"/r/a": ["mode: 0644 -> 0666"]})

    def test_owner_and_group_changes(self):
        _, _, _, _, meta = self.cmp({"/r/a": rec()}, {"/r/a": rec(uid=0, gid=5)})
        self.assertEqual(meta["/r/a"], ["uid: 1000 -> 0", "gid: 1000 -> 5"])

    def test_content_and_mode_change_report_both(self):
        modified, _, _, _, meta = self.cmp({"/r/a": rec()}, {"/r/a": rec(sha="bb", mode=0o600)})
        self.assertEqual(modified, ["/r/a"])
        self.assertIn("/r/a", meta)

    def test_added_and_deleted(self):
        modified, added, deleted, renamed, _ = self.cmp({"/r/old": rec(sha="1")}, {"/r/new": rec(sha="2")})
        self.assertEqual((modified, added, deleted, renamed), ([], ["/r/new"], ["/r/old"], []))

    def test_unique_rename_is_paired(self):
        _, added, deleted, renamed, _ = self.cmp({"/r/a": rec(sha="1")}, {"/r/b": rec(sha="1")})
        self.assertEqual((added, deleted, renamed), ([], [], [("/r/a", "/r/b")]))

    def test_rename_with_permission_change_reports_metadata_on_new_path(self):
        _, _, _, renamed, meta = self.cmp({"/r/a": rec(sha="1")}, {"/r/b": rec(sha="1", mode=0o600)})
        self.assertEqual(renamed, [("/r/a", "/r/b")])
        self.assertEqual(meta, {"/r/b": ["mode: 0644 -> 0600"]})

    def test_ambiguous_two_deleted_one_added_is_not_guessed(self):
        old = {"/r/a": rec(sha="1"), "/r/b": rec(sha="1")}
        _, added, deleted, renamed, _ = self.cmp(old, {"/r/c": rec(sha="1")})
        self.assertEqual((added, deleted, renamed), (["/r/c"], ["/r/a", "/r/b"], []))

    def test_ambiguous_one_deleted_two_added_is_not_guessed(self):
        new = {"/r/b": rec(sha="1"), "/r/c": rec(sha="1")}
        _, added, deleted, renamed, _ = self.cmp({"/r/a": rec(sha="1")}, new)
        self.assertEqual((added, deleted, renamed), (["/r/b", "/r/c"], ["/r/a"], []))

    def test_ambiguous_two_and_two_is_not_guessed(self):
        old = {"/r/e1": rec(sha="0"), "/r/e2": rec(sha="0")}
        new = {"/r/e3": rec(sha="0"), "/r/e4": rec(sha="0")}
        _, added, deleted, renamed, _ = self.cmp(old, new)
        self.assertEqual(renamed, [])
        self.assertEqual((added, deleted), (["/r/e3", "/r/e4"], ["/r/e1", "/r/e2"]))

    def test_several_independent_renames(self):
        old = {"/r/a": rec(sha="1"), "/r/b": rec(sha="2")}
        new = {"/r/x": rec(sha="1"), "/r/y": rec(sha="2")}
        _, _, _, renamed, _ = self.cmp(old, new)
        self.assertEqual(renamed, [("/r/a", "/r/x"), ("/r/b", "/r/y")])

    def test_directories_are_never_paired_as_renames(self):
        _, added, deleted, renamed, _ = self.cmp({"/r/d1": rec("dir")}, {"/r/d2": rec("dir")})
        self.assertEqual((added, deleted, renamed), (["/r/d2"], ["/r/d1"], []))

    def test_renamed_symlink_with_same_target_is_paired(self):
        _, _, _, renamed, _ = self.cmp(
            {"/r/l1": rec("symlink", target="x")},
            {"/r/l2": rec("symlink", target="x")},
        )
        self.assertEqual(renamed, [("/r/l1", "/r/l2")])

    def test_file_replaced_by_symlink_is_modified(self):
        modified, _, _, _, _ = self.cmp({"/r/a": rec()}, {"/r/a": rec("symlink", target="/etc/passwd")})
        self.assertEqual(modified, ["/r/a"])

    def test_symlink_retarget_is_modified(self):
        modified, _, _, _, _ = self.cmp({"/r/l": rec("symlink", target="a")}, {"/r/l": rec("symlink", target="b")})
        self.assertEqual(modified, ["/r/l"])

    def test_symlink_same_target_is_unchanged(self):
        result = self.cmp({"/r/l": rec("symlink", target="a")}, {"/r/l": rec("symlink", target="a")})
        self.assertEqual(result, ([], [], [], [], {}))

    def test_directory_replaced_by_file_is_modified(self):
        modified, _, _, _, _ = self.cmp({"/r/x": rec("dir")}, {"/r/x": rec()})
        self.assertEqual(modified, ["/r/x"])

    def test_directory_permission_change(self):
        _, _, _, _, meta = self.cmp({"/r/d": rec("dir", mode=0o755)}, {"/r/d": rec("dir", mode=0o700)})
        self.assertEqual(meta, {"/r/d": ["mode: 0755 -> 0700"]})

    def test_unreadable_path_is_not_deleted(self):
        _, _, deleted, _, _ = self.cmp({"/r/a": rec(), "/r/b": rec()}, {"/r/b": rec()}, {"/r/a": "denied"})
        self.assertEqual(deleted, [])

    def test_everything_inside_unreadable_directory_is_not_deleted(self):
        old = {"/r/d": rec("dir"), "/r/d/x": rec(), "/r/d/y/z": rec(), "/r/other": rec()}
        _, _, deleted, _, _ = self.cmp(old, {}, {"/r/d": "denied"})
        self.assertEqual(deleted, ["/r/other"])

    def test_sibling_with_similar_name_is_still_deleted(self):
        _, _, deleted, _, _ = self.cmp({"/r/bc": rec()}, {}, {"/r/b": "denied"})
        self.assertEqual(deleted, ["/r/bc"])

    def test_results_are_sorted(self):
        old = {"/r/z": rec(sha="1"), "/r/a": rec(sha="2"), "/r/m": rec(sha="3")}
        new = {"/r/z": rec(sha="9"), "/r/a": rec(sha="9"), "/r/m": rec(sha="9")}
        modified, _, _, _, _ = self.cmp(old, new)
        self.assertEqual(modified, ["/r/a", "/r/m", "/r/z"])

    def test_inputs_are_not_modified(self):
        old = {"/r/a": rec(sha="1"), "/r/b": rec(sha="2")}
        new = {"/r/c": rec(sha="1"), "/r/d": rec(sha="3")}
        old_copy, new_copy = copy.deepcopy(old), copy.deepcopy(new)
        self.cmp(old, new)
        self.assertEqual((old, new), (old_copy, new_copy))

    def test_empty_inputs(self):
        self.assertEqual(self.cmp({}, {}), ([], [], [], [], {}))

    def test_everything_deleted_and_everything_added(self):
        _, added, deleted, _, _ = self.cmp({"/r/a": rec(sha="1")}, {})
        self.assertEqual(deleted, ["/r/a"])
        _, added, _, _, _ = self.cmp({}, {"/r/a": rec(sha="1")})
        self.assertEqual(added, ["/r/a"])
