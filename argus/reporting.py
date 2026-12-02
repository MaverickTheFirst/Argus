"""Terminal reporting, interactive confirmation, and UTC audit logging."""

import logging
import time

from .formatting import safe

log = logging.getLogger("argus")
# without this, log calls made before main() attaches a file handler would print to stderr
log.addHandler(logging.NullHandler())


def emit(message, level=logging.WARNING):
    """Print a line to stdout and also record it in the audit log."""
    print(message)
    log.log(level, message)


def add_log_handler(log_path):
    """Attach a file handler that writes UTC-timestamped lines to the log file."""
    handler = logging.FileHandler(log_path, encoding="utf-8")
    formatter = logging.Formatter("%(asctime)s UTC %(levelname)s %(message)s")
    formatter.converter = time.gmtime
    handler.setFormatter(formatter)
    log.setLevel(logging.INFO)
    log.addHandler(handler)
    return handler


def report_changes(changes):
    """Print every difference in a Changes object. Returns True if anything changed."""
    for p in changes.modified:
        emit(f"Modified: {safe(p)}")
    for p in changes.added:
        emit(f"Added: {safe(p)}")
    for p in changes.deleted:
        emit(f"Deleted: {safe(p)}")
    for old, new in changes.renamed:
        emit(f"Renamed: {safe(old)} -> {safe(new)}")
    for p, diffs in sorted(changes.meta.items()):
        print(f"Metadata: {safe(p)}")
        for d in diffs:
            print(f"    {d}")
        log.warning("Metadata: %s (%s)", safe(p), "; ".join(diffs))
    for p, why in sorted(changes.unreadable.items()):
        emit(f"Unreadable: {safe(p)} ({why})")

    if changes.has_changes:
        print()
        emit(f"Summary: {len(changes.modified)} modified, {len(changes.added)} added, "
             f"{len(changes.deleted)} deleted, {len(changes.renamed)} renamed, "
             f"{len(changes.meta)} metadata, {len(changes.unreadable)} unreadable.",
             logging.INFO)
    return changes.has_changes


def confirm(question):
    """Ask a yes/no question; anything but yes (or a closed input) counts as no."""
    try:
        answer = input(f"{question} [y/N] ")
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes")
