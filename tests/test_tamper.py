"""Tests for tampering detection and attack scenarios."""

import hashlib
import json
import os
import shutil
from pathlib import Path

from tests.helpers import ArgusCase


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
        old = self.baseline_bytes()
        (self.tree / "a.txt").write_text("evil\n")
        self.update("--yes")
        (self.tree / "a.txt").write_text("alpha\ndata\n")
        Path(self.baseline).write_bytes(old)
        (self.tree / "a.txt").write_text("data\n")
        self.assertEqual(self.check().code, 0)
