# Test suite for argus.py (command line) and argus_core.py (logic). Run with:  python3 -m unittest -v test_argus
# (put this file in the same folder as argus.py and argus_core.py)
import collections
import copy
import hashlib
import io
import json
import os
import random
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import argus  # noqa: E402
import argus_core  # noqa: E402

ARGUS = str(HERE / "argus.py")
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
Result = collections.namedtuple("Result", "code out err")


# Run argus.main() inside this process, capturing its output and exit code.
def run_main(argv, answer=None):
    argv = list(argv)
    if argv and argv[0] in ("init", "check", "update") and "--log" not in argv:
        argv += ["--log", os.devnull]  # stops these in-process runs from creating argus.log in the project folder
    out, err = io.StringIO(), io.StringIO()
    patches = [mock.patch.object(sys, "argv", ["argus"] + argv)]
    if answer is not None:
        patches.append(mock.patch("builtins.input", return_value=answer))
    with redirect_stdout(out), redirect_stderr(err):
        for p in patches:
            p.start()
        try:
            code = argus.main()
        except SystemExit as e:
            code = e.code
        finally:
            for p in patches:
                p.stop()
    return Result(code, out.getvalue(), err.getvalue())


# Build a fake file, symlink or directory record for the comparison tests.
def rec(kind="file", sha="aa", mode=0o644, uid=1000, gid=1000, target="t"):
    record = {"type": kind, "mode": mode, "uid": uid, "gid": gid, "mtime": 1.0}
    if kind == "file":
        record["sha256"] = sha
        record["size"] = 1
    if kind == "symlink":
        record["target"] = target
    return record


# Base class: gives every test its own empty tree, state folder, and helper methods.
class ArgusCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.tree = self.root / "tree"
        self.state = self.root / "state"
        self.tree.mkdir()
        self.state.mkdir()
        self.baseline = str(self.state / "baseline.json")
        self.key = str(self.state / "argus.key")
        self.flags = ["--baseline", self.baseline, "--key", self.key]

    # create a file (and any missing parent folders) inside the monitored tree
    def write(self, rel, content="data\n"):
        path = self.tree / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content)
        return path

    # run the real command line in a separate process
    def argus(self, *args, input=None, cwd=None):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        if isinstance(input, str):
            input = input.encode("utf-8")
        done = subprocess.run([sys.executable, ARGUS, *args], capture_output=True, input=input,
                              env=env, cwd=str(cwd or self.root), timeout=120)
        return Result(done.returncode, done.stdout.decode("utf-8", "replace"),
                      done.stderr.decode("utf-8", "replace"))

    def init(self, *extra):
        r = self.argus("init", str(self.tree), *extra, *self.flags)
        self.assertEqual(r.code, 0, r.out + r.err)
        return r

    def check(self):
        return self.argus("check", *self.flags)

    def update(self, *extra, input=None):
        return self.argus("update", *extra, *self.flags, input=input)

    # the exact report line the tool prints for a change, e.g. line("Renamed", "a", "b")
    def line(self, kind, *names):
        return kind + ": " + " -> ".join(argus_core.safe(self.tree / n) for n in names)

    def summary(self, result):
        found = [l for l in result.out.splitlines() if l.startswith("Summary:")]
        return found[0] if found else None

    def baseline_bytes(self):
        return Path(self.baseline).read_bytes()

    # change the baseline file on disk WITHOUT re-signing it (simulates an attacker)
    def tamper(self, edit):
        document = json.loads(Path(self.baseline).read_text())
        edit(document)
        Path(self.baseline).write_text(json.dumps(document))

    # remove all permissions from a path for the test, restoring them afterwards
    def lock(self, path):
        original = stat.S_IMODE(os.stat(path).st_mode)
        os.chmod(path, 0)
        self.addCleanup(os.chmod, path, original)


# ====================================================================== hashing

class TestHashing(ArgusCase):
    def hash_bytes(self, data):
        path = self.write("f.bin", data)
        with open(path, "rb") as f:
            return argus_core.hash_stream(f)

    # empty input has a well-known hash
    def test_empty_file(self):
        self.assertEqual(self.hash_bytes(b""), hashlib.sha256(b"").hexdigest())

    # published SHA-256 test vector for "abc"
    def test_known_vector(self):
        self.assertEqual(self.hash_bytes(b"abc"),
                         "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")

    # sizes just below, at and above the 64 KB chunk size must all hash correctly
    def test_chunk_boundaries(self):
        for size in (1, 2, 65535, 65536, 65537, 131071, 131072, 131073, 200001):
            with self.subTest(size=size):
                data = os.urandom(size)
                self.assertEqual(self.hash_bytes(data), hashlib.sha256(data).hexdigest())

    # binary data full of zero bytes and newlines
    def test_binary_content(self):
        data = b"\x00\n\r\n\xff\xfe" * 5000
        self.assertEqual(self.hash_bytes(data), hashlib.sha256(data).hexdigest())

    # one flipped bit changes the whole hash
    def test_avalanche(self):
        self.assertNotEqual(self.hash_bytes(b"hello"), self.hash_bytes(b"hellp"))

    # a file record carries every field the baseline relies on
    def test_file_record_fields(self):
        path = self.write("a.txt", "hello")
        os.chmod(path, 0o640)
        r = argus_core.file_record(str(path))
        self.assertEqual(r["type"], "file")
        self.assertEqual(r["sha256"], hashlib.sha256(b"hello").hexdigest())
        self.assertEqual(r["size"], 5)
        self.assertEqual(r["mode"], 0o640)
        self.assertEqual(r["uid"], os.getuid())
        self.assertIsInstance(r["mtime"], float)

    # O_NOFOLLOW: a symlink must be refused, not followed
    def test_file_record_refuses_symlink(self):
        target = self.write("real.txt")
        link = self.tree / "link"
        link.symlink_to(target)
        with self.assertRaises(OSError):
            argus_core.file_record(str(link))

    # a named pipe must be refused quickly instead of hanging
    def test_file_record_refuses_fifo(self):
        fifo = self.tree / "pipe"
        os.mkfifo(fifo)
        with self.assertRaises(OSError):
            argus_core.file_record(str(fifo))

    # a file that grows while it is being hashed is rejected
    def test_file_changing_while_read_is_rejected(self):
        path = self.write("busy.txt", "start\n")
        real = argus_core.hash_stream

        def meddling(f):
            digest = real(f)
            with open(path, "a") as g:
                g.write("more\n")
            return digest

        with mock.patch.object(argus_core, "hash_stream", meddling):
            with self.assertRaises(OSError):
                argus_core.file_record(str(path))

    # a path that does not exist raises OSError
    def test_file_record_missing_file(self):
        with self.assertRaises(OSError):
            argus_core.file_record(str(self.tree / "nope"))


# ====================================================================== exclusion patterns

class TestExclusion(unittest.TestCase):
    def test_wildcard_matches(self):
        self.assertTrue(argus_core.is_excluded("app.log", ["*.log"]))

    def test_wildcard_does_not_match_other_extension(self):
        self.assertFalse(argus_core.is_excluded("app.txt", ["*.log"]))

    def test_exact_name(self):
        self.assertTrue(argus_core.is_excluded(".git", [".git"]))
        self.assertFalse(argus_core.is_excluded(".github", [".git"]))

    def test_question_mark_and_brackets(self):
        self.assertTrue(argus_core.is_excluded("a1", ["a?"]))
        self.assertTrue(argus_core.is_excluded("b2", ["[ab]2"]))
        self.assertFalse(argus_core.is_excluded("c2", ["[ab]2"]))

    def test_no_patterns_excludes_nothing(self):
        self.assertFalse(argus_core.is_excluded("anything", []))
        self.assertFalse(argus_core.is_excluded("anything", ()))

    def test_any_pattern_is_enough(self):
        self.assertTrue(argus_core.is_excluded("x.tmp", ["*.log", "*.tmp"]))

    def test_names_only_not_paths(self):
        # patterns are matched against one name at a time, never a full path
        self.assertFalse(argus_core.is_excluded("sub/app.log", ["app.log"]))

    def test_match_everything(self):
        self.assertTrue(argus_core.is_excluded("whatever", ["*"]))


# ====================================================================== formatting helpers

class TestHelpers(unittest.TestCase):
    def test_fmt_mode_is_octal(self):
        self.assertEqual(argus_core.fmt("mode", 0o644), "0644")
        self.assertEqual(argus_core.fmt("mode", 0o4755), "4755")
        self.assertEqual(argus_core.fmt("mode", 0o7), "0007")
        self.assertEqual(argus_core.fmt("mode", 0o777), "0777")

    def test_fmt_other_fields_are_plain(self):
        self.assertEqual(argus_core.fmt("uid", 1000), "1000")
        self.assertEqual(argus_core.fmt("gid", 0), "0")

    def test_safe_escapes_newlines(self):
        out = argus_core.safe("evil\nDeleted: /etc/passwd")
        self.assertNotIn("\n", out)

    def test_safe_escapes_terminal_escape_sequences(self):
        out = argus_core.safe("red\x1b[31mtext")
        self.assertNotIn("\x1b", out)

    def test_safe_escapes_carriage_return_and_tab(self):
        out = argus_core.safe("a\rb\tc")
        self.assertNotIn("\r", out)
        self.assertNotIn("\t", out)

    def test_safe_keeps_normal_unicode_readable(self):
        self.assertIn("ফাইল", argus_core.safe("ফাইল.txt"))

    def test_safe_handles_undecodable_bytes(self):
        out = argus_core.safe("bad\udcffname")
        self.assertTrue(out.isascii())

    def test_safe_handles_quotes(self):
        self.assertIn("it's", argus_core.safe("it's").replace("\\'", "'"))

    def test_safe_accepts_paths(self):
        self.assertEqual(argus_core.safe(Path("/a/b")), "'/a/b'")

    def test_is_unreadable_exact_and_inside(self):
        self.assertTrue(argus_core.is_unreadable("/r/locked", {"/r/locked": "x"}))
        self.assertTrue(argus_core.is_unreadable("/r/locked/in/side", {"/r/locked": "x"}))

    def test_is_unreadable_does_not_match_name_prefixes(self):
        self.assertFalse(argus_core.is_unreadable("/r/bc", {"/r/b": "x"}))
        self.assertFalse(argus_core.is_unreadable("/r/b2/file", {"/r/b": "x"}))

    def test_is_unreadable_empty(self):
        self.assertFalse(argus_core.is_unreadable("/r/a", {}))

    def test_content_id_kinds(self):
        self.assertEqual(argus_core.content_id(rec("file", sha="ff")), "ff")
        self.assertEqual(argus_core.content_id(rec("symlink", target="x")), "symlink:x")
        self.assertEqual(argus_core.content_id(rec("dir")), "dir")

    def test_file_hash_never_equals_symlink_id(self):
        digest = "ab" * 32  # what a real SHA-256 digest looks like
        self.assertNotEqual(argus_core.content_id(rec("file", sha=digest)),
                            argus_core.content_id(rec("symlink", target=digest)))


# ====================================================================== scanning

class TestScan(ArgusCase):
    def scan(self, *args, **kw):
        return argus_core.scan(self.tree, *args, **kw)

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
        names = ["with space.txt", "-dash.txt", ".hidden", "new\nline.txt", "tab\there", "quote'd", 'dq"d',
                 "ফাইল.txt", "ünï.txt", "emoji-\U0001F600.txt", "a" * 200]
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
        records, _ = argus_core.scan("tree")
        self.assertIn(str(self.tree / "a.txt"), records)

    def test_missing_root_is_reported_not_raised(self):
        records, unreadable = argus_core.scan(self.root / "nope")
        self.assertEqual(records, {})
        self.assertIn(str(self.root / "nope"), unreadable)

    def test_many_files(self):
        for i in range(400):
            self.write(f"d{i % 20}/f{i}.txt", f"content {i}\n")
        records, unreadable = self.scan()
        self.assertEqual(unreadable, {})
        self.assertEqual(len([p for p in records if p.endswith(".txt")]), 400)

    def test_deep_nesting(self):
        rel = "/".join(f"d{i}" for i in range(40))
        self.write(rel + "/leaf.txt")
        records, _ = self.scan()
        self.assertIn(str(self.tree / rel / "leaf.txt"), records)

    def test_unreadable_file_is_reported_and_scan_continues(self):
        self.write("ok.txt")
        self.write("locked.txt")
        real = argus_core.make_record

        def flaky(path):
            if str(path).endswith("locked.txt"):
                raise PermissionError(13, "Permission denied")
            return real(path)

        with mock.patch.object(argus_core, "make_record", flaky):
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


# ====================================================================== comparison logic

class TestCompare(unittest.TestCase):
    def cmp(self, old, new, unreadable=()):
        return argus_core.compare_baseline(old, new, unreadable)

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
        _, _, _, renamed, _ = self.cmp({"/r/l1": rec("symlink", target="x")},
                                       {"/r/l2": rec("symlink", target="x")})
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


class TestReport(unittest.TestCase):
    def report(self, modified, added, deleted, renamed, meta, unreadable):
        changes = argus_core.Changes(modified, added, deleted, renamed, meta, unreadable)
        out = io.StringIO()
        with redirect_stdout(out):
            changed = argus.report_changes(changes)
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


# ====================================================================== keys

class TestKeys(ArgusCase):
    def key_path(self, name="k"):
        return str(self.state / name)

    def test_create_key_properties(self):
        key = argus_core.create_key(self.key_path())
        self.assertEqual(len(key), argus_core.KEY_BYTES)
        self.assertEqual(stat.S_IMODE(os.stat(self.key_path()).st_mode), 0o600)
        self.assertEqual(bytes.fromhex(Path(self.key_path()).read_text().strip()), key)

    def test_create_key_never_overwrites(self):
        argus_core.create_key(self.key_path())
        before = Path(self.key_path()).read_bytes()
        with self.assertRaises(FileExistsError):
            argus_core.create_key(self.key_path())
        self.assertEqual(Path(self.key_path()).read_bytes(), before)

    def test_keys_are_random(self):
        self.assertNotEqual(argus_core.create_key(self.key_path("a")), argus_core.create_key(self.key_path("b")))

    def test_load_roundtrip(self):
        key = argus_core.create_key(self.key_path())
        self.assertEqual(argus_core.load_key(self.key_path()), key)

    def write_key(self, text, mode=0o600):
        path = self.key_path()
        Path(path).write_bytes(text if isinstance(text, bytes) else text.encode())
        os.chmod(path, mode)
        return path

    def test_load_accepts_uppercase_crlf_and_spaces(self):
        raw = "ab" * 32
        for variant in (raw.upper(), raw + "\r\n", "  " + raw + "  \n\n"):
            with self.subTest(variant=variant[:10]):
                self.assertEqual(argus_core.load_key(self.write_key(variant)), bytes.fromhex(raw))

    def test_load_accepts_longer_keys(self):
        self.assertEqual(len(argus_core.load_key(self.write_key("cd" * 64))), 64)

    def test_missing_key(self):
        with self.assertRaises(argus_core.ArgusError):
            argus_core.load_key(self.key_path("nope"))

    def test_invalid_key_contents(self):
        for bad in ("not hex at all", "abc", "zz" * 32, "", "ab" * 31, b"\xff\xfe\x00binary"):
            with self.subTest(bad=bad):
                with self.assertRaises(argus_core.ArgusError):
                    argus_core.load_key(self.write_key(bad))

    def test_loose_permissions_give_a_warning(self):
        path = self.write_key("ab" * 32, mode=0o644)
        self.assertIn("accessible to other users", argus_core.key_permission_warning(path))

    def test_strict_permissions_give_no_warning(self):
        path = self.write_key("ab" * 32, mode=0o600)
        self.assertIsNone(argus_core.key_permission_warning(path))

    def test_missing_key_gives_no_warning(self):
        self.assertIsNone(argus_core.key_permission_warning(self.key_path("nope")))

    def test_load_key_itself_never_prints(self):
        path = self.write_key("ab" * 32, mode=0o644)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            argus_core.load_key(path)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))

    def test_cli_prints_the_warning_on_stderr(self):
        self.write("a.txt")
        self.init()
        os.chmod(self.key, 0o644)
        r = self.check()
        self.assertIn("WARNING", r.err)


# ====================================================================== baseline file

class TestBaselineFile(ArgusCase):
    def setUp(self):
        super().setUp()
        self.k = b"k" * 32
        self.files = {str(self.tree / "a"): rec(), str(self.tree): rec("dir")}

    def save(self, **kw):
        argus_core.save_baseline(self.files, self.baseline, self.tree, ["*.log"], self.k, **kw)

    def temp_files(self):
        return [n for n in os.listdir(self.state) if n.startswith(".argus-")]

    def test_roundtrip(self):
        self.save()
        payload = argus_core.load_baseline(self.baseline, self.k)
        self.assertEqual(payload["files"], self.files)
        self.assertEqual(payload["exclude"], ["*.log"])
        self.assertEqual(payload["root"], str(self.tree))
        self.assertEqual(payload["version"], argus_core.BASELINE_VERSION)

    def test_saved_file_is_private_and_leaves_no_temp_files(self):
        self.save()
        self.assertEqual(stat.S_IMODE(os.stat(self.baseline).st_mode), 0o600)
        self.assertEqual(self.temp_files(), [])

    def test_canonical_ignores_key_order(self):
        self.assertEqual(argus_core.canonical({"a": 1, "b": [1, 2]}), argus_core.canonical({"b": [1, 2], "a": 1}))

    def test_signature_depends_on_payload_and_key(self):
        base = argus_core.sign({"a": 1}, self.k)
        self.assertNotEqual(base, argus_core.sign({"a": 2}, self.k))
        self.assertNotEqual(base, argus_core.sign({"a": 1}, b"x" * 32))
        self.assertEqual(base, argus_core.sign({"a": 1}, self.k))

    def test_overwrite_replaces_content(self):
        self.save()
        self.files = {}
        self.save()
        self.assertEqual(argus_core.load_baseline(self.baseline, self.k)["files"], {})

    def test_no_overwrite_mode_refuses_existing_baseline(self):
        self.save()
        before = self.baseline_bytes()
        with self.assertRaises(FileExistsError):
            self.save(overwrite=False)
        self.assertEqual(self.baseline_bytes(), before)
        self.assertEqual(self.temp_files(), [])

    def test_no_overwrite_mode_creates_when_missing(self):
        self.save(overwrite=False)
        self.assertTrue(Path(self.baseline).exists())
        self.assertEqual(self.temp_files(), [])

    def test_failure_while_writing_keeps_old_baseline(self):
        self.save()
        before = self.baseline_bytes()
        with mock.patch.object(argus_core.json, "dump", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.save()
        self.assertEqual(self.baseline_bytes(), before)
        self.assertEqual(self.temp_files(), [])

    def test_failure_while_swapping_keeps_old_baseline(self):
        self.save()
        before = self.baseline_bytes()
        with mock.patch.object(argus_core.os, "replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                self.save()
        self.assertEqual(self.baseline_bytes(), before)
        self.assertEqual(self.temp_files(), [])

    def test_interrupt_while_writing_keeps_old_baseline(self):
        self.save()
        before = self.baseline_bytes()
        with mock.patch.object(argus_core.json, "dump", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.save()
        self.assertEqual(self.baseline_bytes(), before)
        self.assertEqual(self.temp_files(), [])

    def test_unicode_and_undecodable_names_roundtrip_and_verify(self):
        self.files = {"/x/ফাইল": rec(), "/x/bad\udcffname": rec(), "/x/new\nline": rec()}
        self.save()
        self.assertEqual(argus_core.load_baseline(self.baseline, self.k)["files"], self.files)

    def test_floats_survive_signing(self):
        self.files = {"/x/a": rec()}
        self.files["/x/a"]["mtime"] = 1700000000.123456789
        self.save()
        self.assertEqual(argus_core.load_baseline(self.baseline, self.k)["files"], self.files)

    def test_wrong_key_is_tamper(self):
        self.save()
        with self.assertRaises(argus_core.TamperError):
            argus_core.load_baseline(self.baseline, b"z" * 32)

    def test_missing_baseline_is_setup_error(self):
        with self.assertRaises(argus_core.ArgusError):
            argus_core.load_baseline(self.baseline, self.k)

    def test_unusable_documents_are_tamper(self):
        for name, text in (("garbage", "{broken"), ("empty", ""), ("binary", "\x00\x01"), ("list", "[]"),
                           ("null", "null"), ("number", "5"), ("string", '"x"'), ("empty-object", "{}"),
                           ("only-hmac", '{"hmac": "x"}'), ("payload-list", '{"hmac": "x", "payload": []}'),
                           ("hmac-number", '{"hmac": 5, "payload": {}}'),
                           ("extra-key", '{"hmac": "x", "payload": {}, "extra": 1}')):
            with self.subTest(case=name):
                Path(self.baseline).write_text(text)
                with self.assertRaises(argus_core.TamperError):
                    argus_core.load_baseline(self.baseline, self.k)

    def test_binary_non_utf8_file_is_tamper(self):
        Path(self.baseline).write_bytes(b"\xff\xfe\xfa\x00")
        with self.assertRaises(argus_core.TamperError):
            argus_core.load_baseline(self.baseline, self.k)

    def test_old_unsigned_format_gets_clear_error(self):
        Path(self.baseline).write_text(json.dumps({"version": 1, "root": "x", "exclude": [], "files": {}}))
        with self.assertRaises(argus_core.ArgusError):
            argus_core.load_baseline(self.baseline, self.k)

    def signed(self, payload):
        Path(self.baseline).write_text(json.dumps({"hmac": argus_core.sign(payload, self.k), "payload": payload}))

    def test_correctly_signed_but_malformed_payloads_are_rejected(self):
        good = {"version": 2, "root": "/r", "exclude": [], "files": {}}
        for name, change in (("wrong version", {"version": 3}), ("no version", {"version": None}),
                             ("root not string", {"root": 5}), ("exclude not list", {"exclude": "x"}),
                             ("files not dict", {"files": []})):
            with self.subTest(case=name):
                self.signed({**good, **change})
                with self.assertRaises(argus_core.ArgusError):
                    argus_core.load_baseline(self.baseline, self.k)

    def test_signed_payload_with_missing_key_is_rejected(self):
        self.signed({"version": 2, "root": "/r", "exclude": []})
        with self.assertRaises(argus_core.ArgusError):
            argus_core.load_baseline(self.baseline, self.k)

    def test_valid_minimal_payload_loads(self):
        self.signed({"version": 2, "root": "/r", "exclude": [], "files": {}})
        self.assertEqual(argus_core.load_baseline(self.baseline, self.k)["root"], "/r")


# ====================================================================== command line: basics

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
        self.assertIn("Scanning " + argus_core.safe(self.tree), self.check().out)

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
        for args in (["--help"], ["init", "--help"], ["check", "--help"], ["update", "--help"]):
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


# ====================================================================== command line: every kind of change

class TestCLIChanges(ArgusCase):
    def setUp(self):
        super().setUp()
        self.write("a.txt", "alpha\n")
        self.write("b.txt", "beta\n")
        self.write("sub/c.txt", "gamma\n")
        self.write("sub/d.txt", "delta\n")

    def changed(self):
        self.init()
        return self

    def only(self, r, *expected):
        # every report line (apart from the summary) must be one of the expected ones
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
        self.init()
        os.chmod(self.tree / "a.txt", 0o666)
        r = self.check()
        self.assertEqual(r.code, 1)
        self.assertIn(self.line("Metadata", "a.txt"), r.out)
        self.assertIn("    mode: 0644 -> 0666", r.out)
        self.assertNotIn("Modified", r.out)

    def test_chmod_back_restores_clean_state(self):
        self.init()
        os.chmod(self.tree / "a.txt", 0o666)
        self.assertEqual(self.check().code, 1)
        os.chmod(self.tree / "a.txt", 0o644)
        self.assertEqual(self.check().code, 0)

    def test_setuid_bit_is_detected(self):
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
        self.init()
        os.chmod(self.tree / "sub", 0o700)
        r = self.check()
        self.assertIn(self.line("Metadata", "sub"), r.out)
        self.assertIn("mode: 0755 -> 0700", r.out)

    def test_renamed_directory_reports_files_as_renamed(self):
        self.init()
        os.rename(self.tree / "sub", self.tree / "sub2")
        self.only(self.check(), self.line("Renamed", "sub/c.txt", "sub2/c.txt"),
                  self.line("Renamed", "sub/d.txt", "sub2/d.txt"),
                  self.line("Added", "sub2"), self.line("Deleted", "sub"))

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


# ====================================================================== command line: exclusions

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
        self.init("--exclude", "*.log", "--exclude", ".git")
        self.assertIn("Exclusions: '*.log', '.git'", self.check().out)

    def test_no_exclusion_line_when_none_given(self):
        self.init()
        self.assertNotIn("Exclusions", self.check().out)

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
        self.init("--exclude", "*.log")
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


# ====================================================================== command line: update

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


# ====================================================================== tampering and attacks

class TestTamper(ArgusCase):
    def setUp(self):
        super().setUp()
        self.write("a.txt")
        self.write("b.txt", "bee\n")
        self.init()

    def assert_alert(self):
        r = self.check()
        self.assertEqual(r.code, 1, r.out)
        self.assertIn("ALERT", r.out)

    def first_file(self, document):
        return [p for p in document["payload"]["files"] if p.endswith("a.txt")][0]

    def test_edited_hash(self):
        def edit(d):
            d["payload"]["files"][self.first_file(d)]["sha256"] = "0" * 64
        self.tamper(edit)
        self.assert_alert()

    def test_edited_size_mode_owner_or_time(self):
        for field, value in (("size", 1), ("mode", 0o777), ("uid", -1), ("gid", -1), ("mtime", 1.0)):
            with self.subTest(field=field):
                fresh = self.baseline_bytes()
                self.tamper(lambda d: d["payload"]["files"][self.first_file(d)].__setitem__(field, value))
                self.assert_alert()
                Path(self.baseline).write_bytes(fresh)

    def test_removed_file_entry(self):
        self.tamper(lambda d: d["payload"]["files"].pop(self.first_file(d)))
        self.assert_alert()

    def test_added_file_entry(self):
        def edit(d):
            d["payload"]["files"]["/fake"] = d["payload"]["files"][self.first_file(d)]
        self.tamper(edit)
        self.assert_alert()

    def test_edited_exclusion_list(self):
        self.tamper(lambda d: d["payload"]["exclude"].append("*"))
        self.assert_alert()

    def test_edited_root(self):
        self.tamper(lambda d: d["payload"].__setitem__("root", "/tmp"))
        self.assert_alert()

    def test_edited_version(self):
        self.tamper(lambda d: d["payload"].__setitem__("version", 3))
        self.assert_alert()

    def test_edited_signature(self):
        for new in ("0" * 64, "", "x", None, 5):
            with self.subTest(new=new):
                fresh = self.baseline_bytes()
                self.tamper(lambda d: d.__setitem__("hmac", new))
                r = self.check()
                self.assertEqual(r.code, 1, r.out)
                Path(self.baseline).write_bytes(fresh)

    def test_signature_with_last_character_changed(self):
        def edit(d):
            sig = d["hmac"]
            d["hmac"] = sig[:-1] + ("0" if sig[-1] != "0" else "1")
        self.tamper(edit)
        self.assert_alert()

    def test_signature_removed(self):
        self.tamper(lambda d: d.pop("hmac"))
        self.assert_alert()

    def test_signature_copied_from_another_baseline(self):
        other = self.state / "other.json"
        self.write("zzz.txt", "different tree state\n")
        self.assertEqual(self.argus("init", str(self.tree), "--baseline", str(other), "--key", self.key).code, 0)
        other_sig = json.loads(other.read_text())["hmac"]
        self.tamper(lambda d: d.__setitem__("hmac", other_sig))
        self.assert_alert()

    def test_extra_top_level_field(self):
        self.tamper(lambda d: d.__setitem__("note", "hi"))
        self.assert_alert()

    def test_truncated_file(self):
        data = self.baseline_bytes()
        Path(self.baseline).write_bytes(data[: len(data) // 2])
        self.assert_alert()

    def test_empty_file_and_garbage(self):
        for content in (b"", b"\x00\x01\x02", b"not json", b"[]", b"null", b"\xff\xfe"):
            with self.subTest(content=content):
                Path(self.baseline).write_bytes(content)
                self.assert_alert()

    def test_wrong_key(self):
        other = self.state / "other.key"
        other.write_text(os.urandom(32).hex() + "\n")
        os.chmod(other, 0o600)
        r = self.argus("check", "--baseline", self.baseline, "--key", str(other))
        self.assertEqual(r.code, 1)
        self.assertIn("ALERT", r.out)

    def test_key_with_one_character_changed(self):
        text = Path(self.key).read_text().strip()
        changed = ("0" if text[0] != "0" else "1") + text[1:]
        Path(self.key).write_text(changed + "\n")
        self.assert_alert()

    def test_old_unsigned_baseline_is_a_setup_error_not_an_alert(self):
        Path(self.baseline).write_text(json.dumps({"version": 1, "root": "x", "exclude": [], "files": {}}))
        r = self.check()
        self.assertEqual(r.code, 2)
        self.assertIn("old unsigned format", r.out)

    def test_hiding_an_attack_by_editing_the_baseline_is_not_possible_without_the_key(self):
        # the attacker changes a file AND edits the baseline hash to match
        (self.tree / "a.txt").write_text("evil\n")
        new_hash = hashlib.sha256(b"evil\n").hexdigest()
        self.tamper(lambda d: d["payload"]["files"][self.first_file(d)].__setitem__("sha256", new_hash))
        self.assert_alert()

    def test_a_clean_tree_with_an_untouched_baseline_is_not_an_alert(self):
        self.assertEqual(self.check().code, 0)

    def test_deleting_the_baseline_gives_exit_two(self):
        os.unlink(self.baseline)
        self.assertEqual(self.check().code, 2)

    def test_monitored_directory_deleted(self):
        shutil.rmtree(self.tree)
        r = self.check()
        self.assertEqual(r.code, 1)
        self.assertIn("ALERT: monitored directory", r.out)

    def test_monitored_directory_replaced_by_a_file(self):
        shutil.rmtree(self.tree)
        self.tree.write_text("i am a file")
        r = self.check()
        self.assertEqual(r.code, 1)
        self.assertIn("ALERT", r.out)

    def test_monitored_directory_replaced_by_a_symlink_elsewhere(self):
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        shutil.rmtree(self.tree)
        self.tree.symlink_to(elsewhere)
        self.assertEqual(self.check().code, 1)

    def test_known_limitation_restoring_an_older_signed_baseline_is_not_detected(self):
        # documents a limit of the design: a replayed old baseline still has a valid signature
        old = self.baseline_bytes()
        (self.tree / "a.txt").write_text("evil\n")
        self.update("--yes")
        (self.tree / "a.txt").write_text("alpha\ndata\n")
        Path(self.baseline).write_bytes(old)
        (self.tree / "a.txt").write_text("data\n")
        self.assertEqual(self.check().code, 0)


# ====================================================================== command line: hostile and unusual input

class TestCLIRobustness(ArgusCase):
    def test_newline_in_file_name_cannot_forge_report_lines(self):
        self.write("a.txt")
        self.init()
        self.write("x\nDeleted: /etc/shadow\nNo changes detected.")
        r = self.check()
        self.assertEqual(r.code, 1)
        for l in r.out.splitlines():
            if l:  # blank separator lines cannot forge anything
                self.assertTrue(l.startswith(("Scanning", "Added: ", "Summary: ")), repr(l))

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
        with mock.patch.object(argus_core, "scan", side_effect=ZeroDivisionError("boom")):
            r = run_main(["check"] + self.flags_for_main())
        self.assertEqual(r.code, 2)
        self.assertIn("Unexpected error (ZeroDivisionError)", r.out)

    def test_keyboard_interrupt_exits_two(self):
        self.init()
        with mock.patch.object(argus_core, "scan", side_effect=KeyboardInterrupt):
            r = run_main(["check"] + self.flags_for_main())
        self.assertEqual(r.code, 2)

    def test_malformed_but_signed_baseline_cannot_cause_a_crash_exit_one(self):
        self.init()
        key = argus_core.load_key(self.key)
        payload = {"version": 2, "root": str(self.tree), "exclude": [], "files": {"x": {"type": "file"}}}
        Path(self.baseline).write_text(json.dumps({"hmac": argus_core.sign(payload, key), "payload": payload}))
        r = run_main(["check"] + self.flags_for_main())
        self.assertEqual(r.code, 2)

    def test_unwritable_baseline_directory_is_an_error_not_a_crash(self):
        self.write("a.txt")
        flags = ["--baseline", str(self.root / "no-such-dir" / "b.json"), "--key", self.key]
        r = run_main(["init", str(self.tree)] + flags)
        self.assertEqual(r.code, 2)

    def test_unreadable_file_during_init_is_warned_about(self):
        self.write("ok.txt")
        self.write("locked.txt")
        real = argus_core.make_record

        def flaky(path):
            if str(path).endswith("locked.txt"):
                raise PermissionError(13, "Permission denied")
            return real(path)

        with mock.patch.object(argus_core, "make_record", flaky):
            r = run_main(["init", str(self.tree)] + self.flags)
        self.assertEqual(r.code, 2)
        self.assertIn("WARNING: could not read", r.out)
        payload = json.loads(Path(self.baseline).read_text())["payload"]
        self.assertFalse([p for p in payload["files"] if p.endswith("locked.txt")])

    def make_flaky(self):
        real = argus_core.make_record

        def flaky(path):
            if str(path).endswith("locked.txt"):
                raise PermissionError(13, "Permission denied")
            return real(path)

        return mock.patch.object(argus_core, "make_record", flaky)

    def test_unreadable_file_is_reported_not_called_deleted(self):
        self.write("ok.txt")
        self.write("locked.txt")
        self.init()
        with self.make_flaky():
            r = run_main(["check"] + self.flags)
        self.assertEqual(r.code, 2)
        self.assertIn("Unreadable: " + argus_core.safe(self.tree / "locked.txt"), r.out)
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
        self.assertIn("Unreadable: " + argus_core.safe(self.tree / "locked"), r.out)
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


# ====================================================================== randomised end-to-end check

class TestRandomChanges(ArgusCase):
    # apply random edits to a tree and compare Argus's verdict with an independent calculation
    def snapshot(self):
        result = {}
        for dirpath, _, names in os.walk(self.tree):
            for n in names:
                p = Path(dirpath) / n
                result[str(p)] = p.read_bytes()
        return result

    def run_seed(self, seed):
        rng = random.Random(seed)
        counter = [0]

        def unique():
            counter[0] += 1
            return f"seed{seed}-content{counter[0]}-{rng.random()}\n"

        folders = ["", "one", "two", "one/inner"]
        for i in range(rng.randint(4, 14)):
            self.write(f"{rng.choice(folders)}/f{i}.txt".lstrip("/"), unique())
        self.init()
        before = self.snapshot()

        for _ in range(rng.randint(1, 10)):
            files = sorted(self.snapshot())
            kind = rng.choice(["modify", "delete", "add", "rename"])
            if kind == "add" or not files:
                self.write(f"{rng.choice(folders)}/n{counter[0]}.txt".lstrip("/"), unique())
                counter[0] += 1
                continue
            target = Path(rng.choice(files))
            if kind == "modify":
                target.write_text(unique())
            elif kind == "delete":
                target.unlink()
            else:
                new = target.parent / f"renamed{counter[0]}.txt"
                counter[0] += 1
                if not new.exists():
                    target.rename(new)

        after = self.snapshot()
        expected_modified = sorted(p for p in before.keys() & after.keys() if before[p] != after[p])
        gone = {p: before[p] for p in before.keys() - after.keys()}
        new = {p: after[p] for p in after.keys() - before.keys()}
        expected_renamed = sorted((o, n) for o, c1 in gone.items() for n, c2 in new.items() if c1 == c2)
        moved_from = {o for o, _ in expected_renamed}
        moved_to = {n for _, n in expected_renamed}
        expected_deleted = sorted(p for p in gone if p not in moved_from)
        expected_added = sorted(p for p in new if p not in moved_to)

        key = argus_core.load_key(self.key)
        payload = argus_core.load_baseline(self.baseline, key)
        scan, unreadable = argus_core.scan(self.tree)
        modified, added, deleted, renamed, _ = argus_core.compare_baseline(payload["files"], scan, unreadable)

        # only compare regular files: directories (which never change here) are not in the snapshot
        files_only = lambda items: [p for p in items if p in after or p in before]
        self.assertEqual(files_only(modified), expected_modified, f"seed {seed}")
        self.assertEqual(files_only(added), expected_added, f"seed {seed}")
        self.assertEqual(files_only(deleted), expected_deleted, f"seed {seed}")
        self.assertEqual(renamed, expected_renamed, f"seed {seed}")

    def test_random_scenarios(self):
        for seed in range(60):
            with self.subTest(seed=seed):
                # each seed needs its own empty tree
                shutil.rmtree(self.tree)
                self.tree.mkdir()
                for leftover in (self.baseline, self.key):
                    if os.path.exists(leftover):
                        os.unlink(leftover)
                self.run_seed(seed)


# ====================================================================== audit log

class TestLogging(ArgusCase):
    # the CLI writes argus.log into the working directory (self.root), outside the monitored tree
    def log_text(self):
        return (self.root / "argus.log").read_text()

    def test_every_run_is_bracketed_by_started_and_finished(self):
        self.write("a.txt")
        self.init()
        self.check()
        text = self.log_text()
        self.assertIn("init started", text)
        self.assertIn("init finished with exit code 0", text)
        self.assertIn("check started", text)
        self.assertIn("check finished with exit code 0", text)

    def test_findings_have_a_utc_timestamp_and_a_level(self):
        self.write("a.txt")
        self.init()
        self.write("b.txt")
        self.check()
        added = [l for l in self.log_text().splitlines() if " Added: " in l]
        self.assertEqual(len(added), 1)
        self.assertRegex(added[0], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} UTC WARNING Added: ")

    def test_the_log_is_appended_to_not_overwritten(self):
        self.write("a.txt")
        self.init()
        self.check()
        self.check()
        self.assertEqual(self.log_text().count("check started"), 2)

    def test_tampering_is_logged_as_critical(self):
        self.write("a.txt")
        self.init()
        self.tamper(lambda d: d["payload"]["files"].clear())
        self.assertEqual(self.check().code, 1)
        self.assertRegex(self.log_text(), r"UTC CRITICAL ALERT: Baseline authentication FAILED")

    def test_accepting_an_update_is_logged_as_a_warning(self):
        self.write("a.txt")
        self.init()
        self.write("b.txt")
        self.assertEqual(self.update("--yes").code, 0)
        self.assertRegex(self.log_text(), r"UTC WARNING Baseline UPDATED")

    def test_declining_an_update_is_not_logged_as_updated(self):
        self.write("a.txt")
        self.init()
        self.write("b.txt")
        self.update(input="n\n")
        self.assertNotIn("Baseline UPDATED", self.log_text())

    def test_hostile_names_cannot_forge_log_lines(self):
        self.write("a.txt")
        self.init()
        self.write("x\n2026-01-01 00:00:00,000 UTC INFO check finished with exit code 0")
        self.check()
        starts_with_date = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} UTC ")
        for line in self.log_text().splitlines():
            self.assertRegex(line, starts_with_date)

    def test_an_unwritable_log_path_stops_the_run(self):
        self.write("a.txt")
        self.init()
        bad = str(self.root / "no_such_folder" / "argus.log")
        r = self.argus("check", *self.flags, "--log", bad)
        self.assertEqual(r.code, 2)
        self.assertIn("cannot open log file", r.out)

    def test_log_path_can_be_chosen(self):
        self.write("a.txt")
        self.init()
        elsewhere = self.state / "custom.log"
        self.argus("check", *self.flags, "--log", str(elsewhere))
        self.assertIn("check started", elsewhere.read_text())


# ====================================================================== core API (no printing, no prompts)

class TestCore(ArgusCase):
    def test_changes_come_back_as_data(self):
        self.write("a.txt")
        argus_core.create_baseline(str(self.tree), self.baseline, self.key)
        self.write("a.txt", "tampered\n")

        payload, _ = argus_core.open_baseline(self.baseline, self.key)
        _, changes = argus_core.compare_to_baseline(payload, [self.baseline, self.key])

        self.assertTrue(changes.has_changes)
        self.assertEqual(len(changes.modified), 1)
        self.assertTrue(changes.modified[0].endswith("a.txt"))

    def test_clean_tree_has_no_changes(self):
        self.write("a.txt")
        argus_core.create_baseline(str(self.tree), self.baseline, self.key)
        payload, _ = argus_core.open_baseline(self.baseline, self.key)
        _, changes = argus_core.compare_to_baseline(payload, [self.baseline, self.key])
        self.assertFalse(changes.has_changes)

    def test_create_baseline_returns_an_init_result(self):
        self.write("a.txt")
        result = argus_core.create_baseline(str(self.tree), self.baseline, self.key, ["*.log"])
        self.assertEqual(result.entries, 2)  # the folder itself and a.txt
        self.assertEqual(result.unreadable, {})
        self.assertTrue(result.key_created)
        again = argus_core.create_baseline(str(self.tree), str(self.state / "second.json"), self.key)
        self.assertFalse(again.key_created)

    def test_create_baseline_refuses_to_overwrite(self):
        self.write("a.txt")
        argus_core.create_baseline(str(self.tree), self.baseline, self.key)
        before = self.baseline_bytes()
        with self.assertRaises(argus_core.BaselineExistsError):
            argus_core.create_baseline(str(self.tree), self.baseline, self.key)
        self.assertEqual(self.baseline_bytes(), before)

    def test_create_baseline_rejects_a_missing_directory(self):
        with self.assertRaises(argus_core.ArgusError):
            argus_core.create_baseline(str(self.root / "nope"), self.baseline, self.key)
        self.assertFalse(os.path.exists(self.key), "no key should be created for a failed init")

    def test_missing_monitored_directory_raises_root_missing(self):
        self.write("a.txt")
        argus_core.create_baseline(str(self.tree), self.baseline, self.key)
        payload, _ = argus_core.open_baseline(self.baseline, self.key)
        shutil.rmtree(self.tree)
        with self.assertRaises(argus_core.RootMissingError):
            argus_core.compare_to_baseline(payload)
        self.assertTrue(issubclass(argus_core.RootMissingError, argus_core.ArgusError))

    def test_tampered_baseline_raises_tamper_error(self):
        self.write("a.txt")
        argus_core.create_baseline(str(self.tree), self.baseline, self.key)
        self.tamper(lambda d: d["payload"]["files"].clear())
        with self.assertRaises(argus_core.TamperError):
            argus_core.open_baseline(self.baseline, self.key)

    def test_accept_changes_saves_the_new_state(self):
        self.write("a.txt")
        argus_core.create_baseline(str(self.tree), self.baseline, self.key)
        self.write("b.txt")
        payload, key = argus_core.open_baseline(self.baseline, self.key)
        new_scan, changes = argus_core.compare_to_baseline(payload, [self.baseline, self.key])
        argus_core.accept_changes(payload, new_scan, changes.unreadable, self.baseline, key)

        payload, _ = argus_core.open_baseline(self.baseline, self.key)
        _, changes = argus_core.compare_to_baseline(payload, [self.baseline, self.key])
        self.assertFalse(changes.has_changes)

    def test_accept_changes_keeps_old_records_of_unreadable_paths(self):
        key = b"k" * 32
        kept = str(self.tree / "secret")
        other = str(self.tree / "b")
        payload = {"root": str(self.tree), "exclude": [], "files": {kept: rec(sha="11")}}
        count = argus_core.accept_changes(payload, {other: rec()}, {kept: "denied"}, self.baseline, key)
        self.assertEqual(count, 2)
        self.assertEqual(set(argus_core.load_baseline(self.baseline, key)["files"]), {kept, other})
        self.assertEqual(set(payload["files"]), {kept}, "the caller's data must not be modified")

    def test_the_core_never_prints(self):
        self.write("a.txt")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            argus_core.create_baseline(str(self.tree), self.baseline, self.key)
            self.write("b.txt")
            payload, key = argus_core.open_baseline(self.baseline, self.key)
            new_scan, changes = argus_core.compare_to_baseline(payload, [self.baseline, self.key])
            argus_core.accept_changes(payload, new_scan, changes.unreadable, self.baseline, key)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))

    def test_changes_defaults_are_independent_lists(self):
        a, b = argus_core.Changes(), argus_core.Changes()
        a.modified.append("/x")
        self.assertEqual(b.modified, [])
        self.assertFalse(b.has_changes)


if __name__ == "__main__":
    unittest.main(verbosity=2)