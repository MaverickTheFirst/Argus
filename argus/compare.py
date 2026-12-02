"""Baseline-to-scan comparison and rename/metadata diffing logic."""

import os
from collections import defaultdict

from .formatting import fmt

META_FIELDS = ("mode", "uid", "gid")


def is_unreadable(path, unreadable):
    """Return True if path is an unreadable path or sits inside an unreadable folder."""
    return any(path == u or path.startswith(u + os.sep) for u in unreadable)


def content_id(record):
    """Return a value that is equal for two entries exactly when their content is the same."""
    if record["type"] == "file":
        return record["sha256"]
    if record["type"] == "symlink":
        return "symlink:" + record["target"]
    return "dir"


def meta_diffs(old_record, new_record):
    """Return readable descriptions of permission or ownership changes between two records."""
    return [
        f"{field}: {fmt(field, old_record[field])} -> {fmt(field, new_record[field])}"
        for field in META_FIELDS
        if old_record[field] != new_record[field]
    ]


def compare_baseline(old, new, unreadable=()):
    """Compare old records with a new scan; returns (modified, added, deleted, renamed, meta)."""
    old_paths, new_paths = set(old), set(new)
    # paths we could not read are never reported as deleted
    deleted = sorted(p for p in old_paths - new_paths if not is_unreadable(p, unreadable))
    added = sorted(new_paths - old_paths)

    modified, meta = [], {}
    for p in sorted(old_paths & new_paths):
        if content_id(old[p]) != content_id(new[p]):
            modified.append(p)
        diffs = meta_diffs(old[p], new[p])
        if diffs:
            meta[p] = diffs

    # pair a rename only when exactly one deleted and one added path share the same content
    deleted_by_id = defaultdict(list)
    for p in deleted:
        if old[p]["type"] != "dir":
            deleted_by_id[content_id(old[p])].append(p)
    added_by_id = defaultdict(list)
    for p in added:
        if new[p]["type"] != "dir":
            added_by_id[content_id(new[p])].append(p)

    renamed = []
    for cid, old_list in deleted_by_id.items():
        new_list = added_by_id.get(cid, [])
        if len(old_list) == 1 and len(new_list) == 1:
            renamed.append((old_list[0], new_list[0]))
            diffs = meta_diffs(old[old_list[0]], new[new_list[0]])
            if diffs:
                meta[new_list[0]] = diffs

    moved_from = {o for o, _ in renamed}
    moved_to = {n for _, n in renamed}
    still_deleted = [p for p in deleted if p not in moved_from]
    still_added = [p for p in added if p not in moved_to]
    return modified, still_added, still_deleted, sorted(renamed), meta
