"""Tests for baseline serialization, signing, atomic saving, and verification."""

import json
import os
import stat
from pathlib import Path
from unittest import mock

from argus import baseline
from argus.exceptions import ArgusError, TamperError
from tests.helpers import ArgusCase, rec


class TestBaselineFile(ArgusCase):
    def setUp(self):
        super().setUp()
        self.k = b"k" * 32
        self.files = {str(self.tree / "a"): rec(), str(self.tree): rec("dir")}

    def save(self, **kw):
        baseline.save_baseline(self.files, self.baseline, self.tree, ["*.log"], self.k, **kw)

    def temp_files(self):
        return [n for n in os.listdir(self.state) if n.startswith(".argus-")]

    def test_roundtrip(self):
        self.save()
        payload = baseline.load_baseline(self.baseline, self.k)
        self.assertEqual(payload["files"], self.files)
        self.assertEqual(payload["exclude"], ["*.log"])
        self.assertEqual(payload["root"], str(self.tree))
        self.assertEqual(payload["version"], baseline.BASELINE_VERSION)

    def test_saved_file_is_private_and_leaves_no_temp_files(self):
        self.save()
        self.assertEqual(stat.S_IMODE(os.stat(self.baseline).st_mode), 0o600)
        self.assertEqual(self.temp_files(), [])

    def test_canonical_ignores_key_order(self):
        self.assertEqual(baseline.canonical({"a": 1, "b": [1, 2]}), baseline.canonical({"b": [1, 2], "a": 1}))

    def test_signature_depends_on_payload_and_key(self):
        base = baseline.sign({"a": 1}, self.k)
        self.assertNotEqual(base, baseline.sign({"a": 2}, self.k))
        self.assertNotEqual(base, baseline.sign({"a": 1}, b"x" * 32))
        self.assertEqual(base, baseline.sign({"a": 1}, self.k))

    def test_overwrite_replaces_content(self):
        self.save()
        self.files = {}
        self.save()
        self.assertEqual(baseline.load_baseline(self.baseline, self.k)["files"], {})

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
        with mock.patch.object(baseline.json, "dump", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.save()
        self.assertEqual(self.baseline_bytes(), before)
        self.assertEqual(self.temp_files(), [])

    def test_failure_while_swapping_keeps_old_baseline(self):
        self.save()
        before = self.baseline_bytes()
        with mock.patch.object(baseline.os, "replace", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                self.save()
        self.assertEqual(self.baseline_bytes(), before)
        self.assertEqual(self.temp_files(), [])

    def test_interrupt_while_writing_keeps_old_baseline(self):
        self.save()
        before = self.baseline_bytes()
        with mock.patch.object(baseline.json, "dump", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.save()
        self.assertEqual(self.baseline_bytes(), before)
        self.assertEqual(self.temp_files(), [])

    def test_unicode_and_undecodable_names_roundtrip_and_verify(self):
        self.files = {"/x/ফাইল": rec(), "/x/bad\udcffname": rec(), "/x/new\nline": rec()}
        self.save()
        self.assertEqual(baseline.load_baseline(self.baseline, self.k)["files"], self.files)

    def test_floats_survive_signing(self):
        self.files = {"/x/a": rec()}
        self.files["/x/a"]["mtime"] = 1700000000.123456789
        self.save()
        self.assertEqual(baseline.load_baseline(self.baseline, self.k)["files"], self.files)

    def test_wrong_key_is_tamper(self):
        self.save()
        with self.assertRaises(TamperError):
            baseline.load_baseline(self.baseline, b"z" * 32)

    def test_missing_baseline_is_setup_error(self):
        with self.assertRaises(ArgusError):
            baseline.load_baseline(self.baseline, self.k)

    def test_unusable_documents_are_tamper(self):
        for name, text in (("garbage", "{broken"), ("empty", ""), ("binary", "\x00\x01"), ("list", "[]"),
                           ("null", "null"), ("number", "5"), ("string", '"x"'), ("empty-object", "{}"),
                           ("only-hmac", '{"hmac": "x"}'), ("payload-list", '{"hmac": "x", "payload": []}'),
                           ("hmac-number", '{"hmac": 5, "payload": {}}'),
                           ("extra-key", '{"hmac": "x", "payload": {}, "extra": 1}')):
            with self.subTest(case=name):
                Path(self.baseline).write_text(text)
                with self.assertRaises(TamperError):
                    baseline.load_baseline(self.baseline, self.k)

    def test_binary_non_utf8_file_is_tamper(self):
        Path(self.baseline).write_bytes(b"\xff\xfe\xfa\x00")
        with self.assertRaises(TamperError):
            baseline.load_baseline(self.baseline, self.k)

    def test_old_unsigned_format_gets_clear_error(self):
        Path(self.baseline).write_text(json.dumps({"version": 1, "root": "x", "exclude": [], "files": {}}))
        with self.assertRaises(ArgusError):
            baseline.load_baseline(self.baseline, self.k)

    def signed(self, payload):
        Path(self.baseline).write_text(json.dumps({"hmac": baseline.sign(payload, self.k), "payload": payload}))

    def test_correctly_signed_but_malformed_payloads_are_rejected(self):
        good = {"version": 2, "root": "/r", "exclude": [], "files": {}}
        for name, change in (("wrong version", {"version": 3}), ("no version", {"version": None}),
                             ("root not string", {"root": 5}), ("exclude not list", {"exclude": "x"}),
                             ("files not dict", {"files": []})):
            with self.subTest(case=name):
                self.signed({**good, **change})
                with self.assertRaises(ArgusError):
                    baseline.load_baseline(self.baseline, self.k)

    def test_signed_payload_with_missing_key_is_rejected(self):
        self.signed({"version": 2, "root": "/r", "exclude": []})
        with self.assertRaises(ArgusError):
            baseline.load_baseline(self.baseline, self.k)

    def test_valid_minimal_payload_loads(self):
        self.signed({"version": 2, "root": "/r", "exclude": [], "files": {}})
        self.assertEqual(baseline.load_baseline(self.baseline, self.k)["root"], "/r")
