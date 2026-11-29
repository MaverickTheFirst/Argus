import argparse
import logging
import sys
import time
from pathlib import Path

from argus_core import (
    ArgusError, TamperError, RootMissingError,
    safe, key_permission_warning,
    create_baseline, open_baseline, compare_to_baseline, accept_changes,
)

# Exit codes: 0 = clean, 1 = integrity problem found, 2 = the tool could not do its job
# This file is the command-line front end: printing, prompts, logging and exit codes.
# All scanning, signing and comparing lives in argus_core.py.

log = logging.getLogger("argus")
# without this, log calls made before main() attaches a file handler would print to stderr
log.addHandler(logging.NullHandler())


# ---------------------------------------------------------------- output and logging

# Print a line and also record it in the log.
def emit(message, level=logging.WARNING):
    print(message)
    log.log(level, message)


# Attach a file handler that writes timestamped (UTC) lines to the log file.
def add_log_handler(log_path):
    handler = logging.FileHandler(log_path, encoding="utf-8")
    formatter = logging.Formatter("%(asctime)s UTC %(levelname)s %(message)s")
    formatter.converter = time.gmtime
    handler.setFormatter(formatter)
    log.setLevel(logging.INFO)
    log.addHandler(handler)
    return handler


# Print every difference. Returns True if anything changed.
def report_changes(changes):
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


# Ask a yes/no question; anything but yes (or a closed input) counts as no.
def confirm(question):
    try:
        answer = input(f"{question} [y/N] ")
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes")


# ---------------------------------------------------------------- commands

# Create a signed baseline for a directory.
def cmd_init(args):
    result = create_baseline(args.directory, args.baseline, args.key, args.exclude)
    if result.key_created:
        print(f"Created key {args.key}. Keep a copy somewhere safe, away from this machine.")
    else:
        print(f"Using existing key {args.key}")
    print(f"Baseline created: {result.entries} entries -> {args.baseline}")
    log.info("Baseline created for %s: %d entries", safe(Path(args.directory).resolve()), result.entries)
    for p, why in sorted(result.unreadable.items()):
        print(f"WARNING: could not read {safe(p)} ({why}); it is NOT protected")
    return 2 if result.unreadable else 0


# Compare the directory against the baseline. Returns 0 clean, 1 changes, 2 problem.
def cmd_check(args):
    payload, _ = open_baseline(args.baseline, args.key)
    emit(f"Scanning {safe(payload['root'])}", logging.INFO)
    if payload["exclude"]:
        print("Exclusions: " + ", ".join(safe(p) for p in payload["exclude"]))

    try:
        _, changes = compare_to_baseline(payload, [args.baseline, args.key])
    except RootMissingError as e:
        emit(f"ALERT: {e}", logging.CRITICAL)
        return 1

    if report_changes(changes):
        return 1
    if changes.unreadable:
        print("No changes found, but some paths could not be verified.")
        return 2
    print("No changes detected.")
    return 0


# Show the differences and, once confirmed, save the current state as the new baseline.
def cmd_update(args):
    payload, key = open_baseline(args.baseline, args.key)
    new_scan, changes = compare_to_baseline(payload, [args.baseline, args.key])

    if not report_changes(changes):
        print("No changes to accept.")
        return 2 if changes.unreadable else 0

    if not args.yes and not confirm("Accept these changes as the new baseline?"):
        print("Aborted. Baseline unchanged.")
        return 1

    entries = accept_changes(payload, new_scan, changes.unreadable, args.baseline, key)
    print(f"Baseline updated: {entries} entries -> {args.baseline}")
    log.warning("Baseline UPDATED: %d entries (changes accepted)", entries)
    return 2 if changes.unreadable else 0


# ---------------------------------------------------------------- entry point

# Run the chosen command and turn every outcome into an exit code.
def run(args):
    warning = key_permission_warning(args.key)
    if warning:
        print(f"WARNING: {warning}", file=sys.stderr)
        log.warning(warning)

    try:
        return args.func(args)
    except TamperError as e:
        emit(f"ALERT: {e}", logging.CRITICAL)
        return 1
    except ArgusError as e:
        emit(f"Error: {e}", logging.ERROR)
        return 2
    except KeyboardInterrupt:
        print()
        emit("Interrupted.", logging.WARNING)
        return 2
    except Exception as e:
        emit(f"Unexpected error ({type(e).__name__}): {e}", logging.ERROR)
        return 2


# Define the commands, set up logging, and run the chosen command.
def main(argv=None):
    parser = argparse.ArgumentParser(description="Argus: file integrity checker")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="create a new signed baseline")
    p_init.add_argument("directory", help="directory to scan")
    p_init.add_argument("--exclude", action="append", default=[], metavar="PATTERN",
                        help="name pattern to ignore (repeatable)")
    p_init.set_defaults(func=cmd_init)

    p_check = sub.add_parser("check", help="compare against the baseline")
    p_check.set_defaults(func=cmd_check)

    p_update = sub.add_parser("update", help="review changes and accept them as the new baseline")
    p_update.add_argument("--yes", action="store_true", help="accept without asking")
    p_update.set_defaults(func=cmd_update)

    for p in (p_init, p_check, p_update):
        p.add_argument("--baseline", default="baseline.json", help="baseline file path")
        p.add_argument("--key", default="argus.key", help="HMAC key file path")
        p.add_argument("--log", default="argus.log", help="log file path")

    args = parser.parse_args(argv)

    try:
        handler = add_log_handler(args.log)
    except OSError as e:
        print(f"Error: cannot open log file {args.log}: {e.strerror}")
        return 2

    try:
        log.info("%s started", args.command)
        code = run(args)
        log.info("%s finished with exit code %d", args.command, code)
        return code
    finally:
        log.removeHandler(handler)
        handler.close()


if __name__ == "__main__":
    sys.exit(main())