"""High-level core workflows for creating, verifying, and updating baselines.

The core never prints, never asks the user anything, and never exits.
It returns data or raises exceptions so any front end (CLI, GUI) can use it.
"""

import os

from . import baseline, compare, keys, scanner
from .exceptions import ArgusError, BaselineExistsError, RootMissingError
from .formatting import safe
from .models import Changes, InitResult


def merge_excludes(exclude=(), include_defaults=True):
    """Combine default dynamic-file exclusions with user patterns, preserving order."""
    patterns = list(scanner.DEFAULT_EXCLUDES) if include_defaults else []
    for pat in exclude:
        if pat not in patterns:
            patterns.append(pat)
    return patterns


def create_baseline(directory, baseline_path, key_path, exclude=(), skip_paths=(), include_defaults=True):
    """Create and sign a new baseline for a directory."""
    if os.path.exists(baseline_path):
        raise BaselineExistsError(f"Baseline {baseline_path} already exists. Use 'update' to replace it.")
    if not os.path.isdir(directory):
        raise ArgusError(f"{directory} is not a directory.")

    effective_exclude = merge_excludes(exclude, include_defaults=include_defaults)
    key_created = not os.path.exists(key_path)
    key = keys.create_key(key_path) if key_created else keys.load_key(key_path)

    skip = [baseline_path, key_path, *skip_paths]
    files, unreadable = scanner.scan(directory, effective_exclude, skip)
    try:
        baseline.save_baseline(files, baseline_path, directory, effective_exclude, key, overwrite=False)
    except FileExistsError:
        raise BaselineExistsError(f"Baseline {baseline_path} already exists. Use 'update' to replace it.")
    return InitResult(len(files), unreadable, key_created)


def open_baseline(baseline_path, key_path):
    """Load the key and the baseline, and verify the baseline's signature."""
    key = keys.load_key(key_path)
    return baseline.load_baseline(baseline_path, key), key


def compare_to_baseline(payload, skip_paths=()):
    """Scan the baseline's directory and compare it with the baseline."""
    root = payload["root"]
    if not os.path.isdir(root):
        raise RootMissingError(f"monitored directory {safe(root)} is missing or is no longer a directory")
    new_scan, unreadable = scanner.scan(root, payload["exclude"], skip_paths)
    modified, added, deleted, renamed, meta = compare.compare_baseline(payload["files"], new_scan, unreadable)
    return new_scan, Changes(modified, added, deleted, renamed, meta, unreadable)


def accept_changes(payload, new_scan, unreadable, baseline_path, key):
    """Save a new scan as the baseline, keeping old records of paths that could not be read."""
    merged = dict(new_scan)
    for path, record in payload["files"].items():
        if path not in merged and compare.is_unreadable(path, unreadable):
            merged[path] = record
    baseline.save_baseline(merged, baseline_path, payload["root"], payload["exclude"], key)
    return len(merged)
