"""Shared test fixtures and helpers for the Argus test suite."""

import collections
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from argus import cli  # noqa: E402
from argus.formatting import safe  # noqa: E402

IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
Result = collections.namedtuple("Result", "code out err")


def run_main(argv, answer=None):
    """Run argus.cli.main() inside this process, capturing its output and exit code."""
    argv = list(argv)
    if argv and argv[0] in ("init", "check", "update") and "--log" not in argv:
        # stops these in-process runs from creating argus.log in the project folder
        argv += ["--log", os.devnull]
    out, err = io.StringIO(), io.StringIO()
    patches = [mock.patch.object(sys, "argv", ["argus"] + argv)]
    if answer is not None:
        patches.append(mock.patch("builtins.input", return_value=answer))
    with redirect_stdout(out), redirect_stderr(err):
        for p in patches:
            p.start()
        try:
            code = cli.main()
        except SystemExit as e:
            code = e.code
        finally:
            for p in patches:
                p.stop()
    return Result(code, out.getvalue(), err.getvalue())


def rec(kind="file", sha="aa", mode=0o644, uid=1000, gid=1000, target="t"):
    """Build a fake file, symlink, or directory record for comparison tests."""
    record = {"type": kind, "mode": mode, "uid": uid, "gid": gid, "mtime": 1.0}
    if kind == "file":
        record["sha256"] = sha
        record["size"] = 1
    if kind == "symlink":
        record["target"] = target
    return record


class ArgusCase(unittest.TestCase):
    """Base test case providing an isolated tree, state folder, and CLI helpers."""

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

    def write(self, rel, content="data\n"):
        """Create a file (and any missing parent folders) inside the monitored tree."""
        path = self.tree / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content)
        return path

    def argus(self, *args, input=None, cwd=None):
        """Run `python -m argus` in a separate process."""
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        existing_pp = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = str(HERE) + (os.pathsep + existing_pp if existing_pp else "")
        if isinstance(input, str):
            input = input.encode("utf-8")
        done = subprocess.run(
            [sys.executable, "-m", "argus", *args],
            capture_output=True,
            input=input,
            env=env,
            cwd=str(cwd or self.root),
            timeout=120,
        )
        return Result(
            done.returncode,
            done.stdout.decode("utf-8", "replace"),
            done.stderr.decode("utf-8", "replace"),
        )

    def init(self, *extra):
        r = self.argus("init", str(self.tree), *extra, *self.flags)
        self.assertEqual(r.code, 0, r.out + r.err)
        return r

    def check(self):
        return self.argus("check", *self.flags)

    def update(self, *extra, input=None):
        return self.argus("update", *extra, *self.flags, input=input)

    def line(self, kind, *names):
        """Return the exact report line Argus prints for a change."""
        return kind + ": " + " -> ".join(safe(self.tree / n) for n in names)

    def summary(self, result):
        found = [l for l in result.out.splitlines() if l.startswith("Summary:")]
        return found[0] if found else None

    def baseline_bytes(self):
        return Path(self.baseline).read_bytes()

    def tamper(self, edit):
        """Modify the baseline file on disk without re-signing it."""
        document = json.loads(Path(self.baseline).read_text())
        edit(document)
        Path(self.baseline).write_text(json.dumps(document))

    def lock(self, path):
        """Remove all permissions from a path for the test, restoring them afterwards."""
        original = stat.S_IMODE(os.stat(path).st_mode)
        os.chmod(path, 0)
        self.addCleanup(os.chmod, path, original)
