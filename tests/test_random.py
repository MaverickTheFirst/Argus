"""Randomised end-to-end verification tests."""

import os
import random
import shutil
from pathlib import Path

from argus import baseline, compare, keys, scanner
from tests.helpers import ArgusCase


class TestRandomChanges(ArgusCase):
    """Apply random edits to a tree and compare Argus's verdict with an independent calculation."""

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

        key = keys.load_key(self.key)
        payload = baseline.load_baseline(self.baseline, key)
        scan, unreadable = scanner.scan(self.tree)
        modified, added, deleted, renamed, _ = compare.compare_baseline(payload["files"], scan, unreadable)

        # only compare regular files: directories (which never change here) are not in the snapshot
        files_only = lambda items: [p for p in items if p in after or p in before]
        self.assertEqual(files_only(modified), expected_modified, f"seed {seed}")
        self.assertEqual(files_only(added), expected_added, f"seed {seed}")
        self.assertEqual(files_only(deleted), expected_deleted, f"seed {seed}")
        self.assertEqual(renamed, expected_renamed, f"seed {seed}")

    def test_random_scenarios(self):
        for seed in range(60):
            with self.subTest(seed=seed):
                shutil.rmtree(self.tree)
                self.tree.mkdir()
                for leftover in (self.baseline, self.key):
                    if os.path.exists(leftover):
                        os.unlink(leftover)
                self.run_seed(seed)
