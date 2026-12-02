"""Tests for hashing, exclusion matching, and filesystem scanning."""

import hashlib
import os
import socket
import unittest
from unittest import mock

from argus import scanner
from tests.helpers import IS_ROOT, ArgusCase


class TestHashing(ArgusCase):
    def hash_bytes(self, data):
        path = self.write("f.bin", data)
        with open(path, "rb") as f:
            return scanner.hash_stream(f)

    def test_empty_file(self):
        self.assertEqual(self.hash_bytes(b""), hashlib.sha256(b"").hexdigest())

    def test_known_vector(self):
        self.assertEqual(
            self.hash_bytes(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        )

    def test_chunk_boundaries(self):
        for size in (1, 2, 65535, 65536, 65537, 131071, 131072, 131073, 200001):
            with self.subTest(size=size):
                data = os.urandom(size)
                self.assertEqual(self.hash_bytes(data), hashlib.sha256(data).hexdigest())

    def test_binary_content(self):
        data = b"\x00\n\r\n\xff\xfe" * 5000
        self.assertEqual(self.hash_bytes(data), hashlib.sha256(data).hexdigest())

    def test_avalanche(self):
        self.assertNotEqual(self.hash_bytes(b"hello"), self.hash_bytes(b"hellp"))

    def test_file_record_fields(self):
        path = self.write("a.txt", "hello")
        os.chmod(path, 0o640)
        r = scanner.file_record(str(path))
        self.assertEqual(r["type"], "file")
        self.assertEqual(r["sha256"], hashlib.sha256(b"hello").hexdigest())
        self.assertEqual(r["size"], 5)
        self.assertEqual(r["mode"], 0o640)
        self.assertEqual(r["uid"], os.getuid())
        self.assertIsInstance(r["mtime"], float)

    def test_file_record_refuses_symlink(self):
        target = self.write("real.txt")
        link = self.tree / "link"
        link.symlink_to(target)
        with self.assertRaises(OSError):
            scanner.file_record(str(link))

    def test_file_record_refuses_fifo(self):
        fifo = self.tree / "pipe"
        os.mkfifo(fifo)
        with self.assertRaises(OSError):
            scanner.file_record(str(fifo))

    def test_file_changing_while_read_is_rejected(self):
        path = self.write("busy.txt", "start\n")
        real = scanner.hash_stream

        def meddling(f):
            digest = real(f)
            with open(path, "a") as g:
                g.write("more\n")
            return digest

        with mock.patch.object(scanner, "hash_stream", meddling):
            with self.assertRaises(OSError):
                scanner.file_record(str(path))

    def test_file_record_missing_file(self):
        with self.assertRaises(OSError):
            scanner.file_record(str(self.tree / "nope"))


class TestExclusion(unittest.TestCase):
    def test_wildcard_matches(self):
        self.assertTrue(scanner.is_excluded("app.log", ["*.log"]))

    def test_wildcard_does_not_match_other_extension(self):
        self.assertFalse(scanner.is_excluded("app.txt", ["*.log"]))

    def test_exact_name(self):
        self.assertTrue(scanner.is_excluded(".git", [".git"]))
        self.assertFalse(scanner.is_excluded(".github", [".git"]))

    def test_question_mark_and_brackets(self):
        self.assertTrue(scanner.is_excluded("a1", ["a?"]))
        self.assertTrue(scanner.is_excluded("b2", ["[ab]2"]))
        self.assertFalse(scanner.is_excluded("c2", ["[ab]2"]))

    def test_no_patterns_excludes_nothing(self):
        self.assertFalse(scanner.is_excluded("anything", []))
        self.assertFalse(scanner.is_excluded("anything", ()))

    def test_any_pattern_is_enough(self):
        self.assertTrue(scanner.is_excluded("x.tmp", ["*.log", "*.tmp"]))

    def test_names_only_not_paths(self):
        self.assertFalse(scanner.is_excluded("sub/app.log", ["app.log"]))

    def test_match_everything(self):
        self.assertTrue(scanner.is_excluded("whatever", ["*"]))


class TestScan(ArgusCase):
    def scan(self, *args, **kw):
        return scanner.scan(self.tree, *args, **kw)

    def test_empty_directory_has_only_itself(self):
        records, unreadable = self.scan()
        self.assertEqual(list(records), [str(self.tree)])
        self.assertEqual(records[str(self.tree)]["type"], "dir")
        self.assertEqual(unreadable, {})

    def test_nested_files_and_directories(self):
        self.write("a.txt")
        self.write("sub/b.txt")
        self.write("sub/deep/c.txt")
        records, _ = self.scan()
        expected = {str(self.tree / p) for p in ("", "a.txt", "sub", "sub/b.txt", "sub/deep", "sub/deep/c.txt")}
        self.assertEqual(set(records), expected)

    def test_record_types(self):
        self.write("f.txt")
        (self.tree / "d").mkdir()
        (self.tree / "l").symlink_to("f.txt")
        records, _ = self.scan()
        self.assertEqual(records[str(self.tree / "f.txt")]["type"], "file")
        self.assertEqual(records[str(self.tree / "d")]["type"], "dir")
        self.assertEqual(records[str(self.tree / "l")]["type"], "symlink")

    def test_excluded_file_is_skipped(self):
        self.write("keep.txt")
        self.write("drop.log")
        records, _ = self.scan(exclude=["*.log"])
        self.assertIn(str(self.tree / "keep.txt"), records)
        self.assertNotIn(str(self.tree / "drop.log"), records)

    def test_excluded_directory_is_pruned_completely(self):
        self.write(".git/config")
        self.write(".git/objects/aa/bb")
        self.write("keep.txt")
        records, _ = self.scan(exclude=[".git"])
        self.assertFalse([p for p in records if ".git" in p])

    def test_excluded_name_applies_at_every_depth(self):
        self.write("a/x.log")
        self.write("a/b/y.log")
        records, _ = self.scan(exclude=["*.log"])
        self.assertFalse([p for p in records if p.endswith(".log")])

    def test_excluded_symlink_name_is_skipped(self):
        self.write("real.txt")
        (self.tree / "skipme").symlink_to("real.txt")
        records, _ = self.scan(exclude=["skipme"])
        self.assertNotIn(str(self.tree / "skipme"), records)

    def test_skip_paths(self):
        self.write("a.txt")
        self.write("baseline.json")
        records, _ = self.scan(skip_paths=[self.tree / "baseline.json"])
        self.assertNotIn(str(self.tree / "baseline.json"), records)
        self.assertIn(str(self.tree / "a.txt"), records)

    def test_symlink_to_file_records_target_without_following(self):
        self.write("real.txt")
        (self.tree / "link").symlink_to("real.txt")
        records, _ = self.scan()
        self.assertEqual(records[str(self.tree / "link")]["target"], "real.txt")
        self.assertNotIn("sha256", records[str(self.tree / "link")])

    def test_symlink_to_directory_is_not_followed(self):
        self.write("realdir/inner.txt")
        (self.tree / "dirlink").symlink_to("realdir")
        records, _ = self.scan()
        self.assertEqual(records[str(self.tree / "dirlink")]["type"], "symlink")
        self.assertNotIn(str(self.tree / "dirlink" / "inner.txt"), records)
        self.assertIn(str(self.tree / "realdir" / "inner.txt"), records)

    def test_broken_symlink_is_recorded(self):
        (self.tree / "dangling").symlink_to("does-not-exist")
        records, unreadable = self.scan()
        self.assertEqual(records[str(self.tree / "dangling")]["target"], "does-not-exist")
        self.assertEqual(unreadable, {})

    def test_symlink_loop_does_not_hang(self):
        (self.tree / "a").symlink_to("b")
        (self.tree / "b").symlink_to("a")
        records, unreadable = self.scan()
        self.assertEqual(records[str(self.tree / "a")]["type"], "symlink")
        self.assertEqual(unreadable, {})

    def test_symlink_pointing_at_parent_does_not_loop(self):
        (self.tree / "up").symlink_to("..")
        records, _ = self.scan()
        self.assertEqual(records[str(self.tree / "up")]["target"], "..")

    def test_fifo_is_skipped(self):
        os.mkfifo(self.tree / "pipe")
        self.write("a.txt")
        records, unreadable = self.scan()
        self.assertNotIn(str(self.tree / "pipe"), records)
        self.assertEqual(unreadable, {})

    def test_unix_socket_is_skipped(self):
        sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(sock.close)
        sock.bind(str(self.tree / "s.sock"))
        records, _ = self.scan()
        self.assertNotIn(str(self.tree / "s.sock"), records)

    def test_unusual_file_names(self):
        names = [
            "with space.txt", "-dash.txt", ".hidden", "new\nline.txt", "tab\there", "quote'd", 'dq"d',
            "ফাইল.txt", "ünï.txt", "emoji-\U0001F600.txt", "a" * 200,
        ]
        for n in names:
            self.write(n)
        records, unreadable = self.scan()
        self.assertEqual(unreadable, {})
        for n in names:
            with self.subTest(name=n):
                self.assertIn(str(self.tree / n), records)

    def test_undecodable_file_name(self):
        raw = os.fsencode(str(self.tree)) + b"/bad\xffname"
        try:
            with open(raw, "w") as f:
                f.write("x")
        except OSError:
            self.skipTest("file system does not allow undecodable names")
        records, unreadable = self.scan()
        self.assertEqual(unreadable, {})
        self.assertEqual(len([p for p in records if "bad" in p]), 1)

    def test_empty_file(self):
        self.write("empty", "")
        records, _ = self.scan()
        r = records[str(self.tree / "empty")]
        self.assertEqual(r["size"], 0)
        self.assertEqual(r["sha256"], hashlib.sha256(b"").hexdigest())

    def test_permission_bits_recorded_including_setuid(self):
        path = self.write("p.txt")
        os.chmod(path, 0o4755)
        records, _ = self.scan()
        self.assertEqual(records[str(path)]["mode"], 0o4755)

    def test_scan_is_repeatable(self):
        self.write("a.txt")
        self.write("sub/b.txt")
        self.assertEqual(self.scan(), self.scan())

    def test_relative_root_is_resolved_to_absolute_paths(self):
        self.write("a.txt")
        old = os.getcwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, old)
        records, _ = scanner.scan("tree")
        self.assertIn(str(self.tree / "a.txt"), records)

    def test_missing_root_is_reported_not_raised(self):
        records, unreadable = scanner.scan(self.root / "nope")
        self.assertEqual(records, {})
        self.assertIn(str(self.root / "nope"), unreadable)

    def test_many_files(self):
        for i in range(400):
            self.write(f"d{i % 20}/f{i}.txt", f"content {i}\n")
        records, unreadable = self.scan()
        self.assertEqual(unreadable, {})
        self.assertEqual(len([p for p in records if p.endswith(".txt")]), 400)

    def test_deep_nesting(self):
        rel = "/".join(f"d{i}" for i in range(40)) + "/leaf.txt"
        self.write(rel)
        records, _ = self.scan()
        self.assertIn(str(self.tree / rel), records)

    def test_unreadable_file_is_reported_and_scan_continues(self):
        self.write("ok.txt")
        self.write("locked.txt")
        real = scanner.make_record

        def flaky(path):
            if str(path).endswith("locked.txt"):
                raise PermissionError(13, "Permission denied")
            return real(path)

        with mock.patch.object(scanner, "make_record", flaky):
            records, unreadable = self.scan()
        self.assertIn(str(self.tree / "ok.txt"), records)
        self.assertNotIn(str(self.tree / "locked.txt"), records)
        self.assertEqual(unreadable[str(self.tree / "locked.txt")], "Permission denied")

    @unittest.skipIf(IS_ROOT, "root ignores file permissions")
    def test_real_unreadable_file(self):
        path = self.write("secret.txt")
        self.write("ok.txt")
        self.lock(path)
        records, unreadable = self.scan()
        self.assertIn(str(path), unreadable)
        self.assertIn(str(self.tree / "ok.txt"), records)

    @unittest.skipIf(IS_ROOT, "root ignores file permissions")
    def test_real_unreadable_directory_is_reported(self):
        self.write("locked/inner.txt")
        self.write("ok.txt")
        self.lock(self.tree / "locked")
        records, unreadable = self.scan()
        self.assertIn(str(self.tree / "locked"), unreadable)
        self.assertNotIn(str(self.tree / "locked" / "inner.txt"), records)
        self.assertIn(str(self.tree / "ok.txt"), records)
