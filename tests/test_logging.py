"""Tests for UTC audit log output."""

import re

from tests.helpers import ArgusCase


class TestLogging(ArgusCase):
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
