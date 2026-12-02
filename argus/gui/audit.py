"""Audit logging helpers for GUI operations."""

import logging
from contextlib import contextmanager

from ..formatting import safe
from ..reporting import add_log_handler, log


@contextmanager
def audit_session(log_path):
    """Attach the UTC audit log handler for an operation and close it cleanly afterwards.

    Yields None on success, or an OSError message if the log file cannot be opened.
    """
    handler = None
    open_error = None
    try:
        handler = add_log_handler(log_path)
    except OSError as exc:
        open_error = exc.strerror or str(exc)

    try:
        yield open_error
    finally:
        if handler is not None:
            log.removeHandler(handler)
            handler.close()


def log_changes(changes):
    """Record detected changes to the Argus audit log without writing to stdout."""
    for path in changes.modified:
        log.warning("Modified: %s", safe(path))
    for path in changes.added:
        log.warning("Added: %s", safe(path))
    for path in changes.deleted:
        log.warning("Deleted: %s", safe(path))
    for old, new in changes.renamed:
        log.warning("Renamed: %s -> %s", safe(old), safe(new))
    for path, diffs in sorted(changes.meta.items()):
        log.warning("Metadata: %s (%s)", safe(path), "; ".join(diffs))
    for path, why in sorted(changes.unreadable.items()):
        log.warning("Unreadable: %s (%s)", safe(path), why)
    if changes.has_changes:
        log.info(
            "Summary: %d modified, %d added, %d deleted, %d renamed, %d metadata, %d unreadable.",
            len(changes.modified),
            len(changes.added),
            len(changes.deleted),
            len(changes.renamed),
            len(changes.meta),
            len(changes.unreadable),
        )


def log_outcome(command, exit_code):
    """Log the completion of a GUI-driven operation."""
    log.log(logging.INFO, "%s finished with exit code %d", command, exit_code)
