"""Tests for HMAC key creation, loading, and permission warnings."""

import io
import os
import stat
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from argus import keys
from argus.exceptions import ArgusError
from tests.helpers import ArgusCase


class TestKeys(ArgusCase):
    def key_path(self, name="k"):
        return str(self.state / name)

    def test_create_key_properties(self):
        key = keys.create_key(self.key_path())
        self.assertEqual(len(key), keys.KEY_BYTES)
        self.assertEqual(stat.S_IMODE(os.stat(self.key_path()).st_mode), 0o600)
        self.assertEqual(bytes.fromhex(Path(self.key_path()).read_text().strip()), key)

    def test_create_key_never_overwrites(self):
        keys.create_key(self.key_path())
        before = Path(self.key_path()).read_bytes()
        with self.assertRaises(FileExistsError):
            keys.create_key(self.key_path())
        self.assertEqual(Path(self.key_path()).read_bytes(), before)

    def test_keys_are_random(self):
        self.assertNotEqual(keys.create_key(self.key_path("a")), keys.create_key(self.key_path("b")))

    def test_load_roundtrip(self):
        key = keys.create_key(self.key_path())
        self.assertEqual(keys.load_key(self.key_path()), key)

    def write_key(self, text, mode=0o600):
        path = self.key_path()
        Path(path).write_bytes(text if isinstance(text, bytes) else text.encode())
        os.chmod(path, mode)
        return path

    def test_load_accepts_uppercase_crlf_and_spaces(self):
        raw = "ab" * 32
        for variant in (raw.upper(), raw + "\r\n", "  " + raw + "  \n\n"):
            with self.subTest(variant=variant[:10]):
                self.assertEqual(keys.load_key(self.write_key(variant)), bytes.fromhex(raw))

    def test_load_accepts_longer_keys(self):
        self.assertEqual(len(keys.load_key(self.write_key("cd" * 64))), 64)

    def test_missing_key(self):
        with self.assertRaises(ArgusError):
            keys.load_key(self.key_path("nope"))

    def test_invalid_key_contents(self):
        for bad in ("not hex at all", "abc", "zz" * 32, "", "ab" * 31, b"\xff\xfe\x00binary"):
            with self.subTest(bad=bad):
                with self.assertRaises(ArgusError):
                    keys.load_key(self.write_key(bad))

    def test_loose_permissions_give_a_warning(self):
        path = self.write_key("ab" * 32, mode=0o644)
        self.assertIn("accessible to other users", keys.key_permission_warning(path))

    def test_strict_permissions_give_no_warning(self):
        path = self.write_key("ab" * 32, mode=0o600)
        self.assertIsNone(keys.key_permission_warning(path))

    def test_missing_key_gives_no_warning(self):
        self.assertIsNone(keys.key_permission_warning(self.key_path("nope")))

    def test_load_key_itself_never_prints(self):
        path = self.write_key("ab" * 32, mode=0o644)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            keys.load_key(path)
        self.assertEqual((out.getvalue(), err.getvalue()), ("", ""))

    def test_cli_prints_the_warning_on_stderr(self):
        self.write("a.txt")
        self.init()
        os.chmod(self.key, 0o644)
        r = self.check()
        self.assertIn("WARNING", r.err)
