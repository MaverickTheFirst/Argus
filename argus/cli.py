"""Command-line interface front end for Argus.

Exit codes:
    0 = clean
    1 = integrity problem found (or update declined)
    2 = the tool could not do its job
"""

import argparse
import logging
import sys
from pathlib import Path

from .exceptions import ArgusError, RootMissingError, TamperError
from .formatting import safe
from .keys import key_permission_warning
from .operations import accept_changes, compare_to_baseline, create_baseline, open_baseline
from .reporting import add_log_handler, confirm, emit, log, report_changes


def cmd_init(args):
    """Create a signed baseline for a directory."""
    result = create_baseline(
        args.directory,
        args.baseline,
        args.key,
        args.exclude,
        skip_paths=[args.log],
        include_defaults=not args.no_default_excludes,
    )
    if result.key_created:
        print(f"Created key {args.key}. Keep a copy somewhere safe, away from this machine.")
    else:
        print(f"Using existing key {args.key}")
    print(f"Baseline created: {result.entries} entries -> {args.baseline}")
    log.info("Baseline created for %s: %d entries", safe(Path(args.directory).resolve()), result.entries)
    for p, why in sorted(result.unreadable.items()):
        print(f"WARNING: could not read {safe(p)} ({why}); it is NOT protected")
    return 2 if result.unreadable else 0


def cmd_check(args):
    """Compare the directory against the baseline. Returns 0 clean, 1 changes, 2 problem."""
    payload, _ = open_baseline(args.baseline, args.key)
    emit(f"Scanning {safe(payload['root'])}", logging.INFO)
    if payload["exclude"]:
        print("Exclusions: " + ", ".join(safe(p) for p in payload["exclude"]))

    try:
        _, changes = compare_to_baseline(payload, [args.baseline, args.key, args.log])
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


def cmd_update(args):
    """Show the differences and, once confirmed, save the current state as the new baseline."""
    payload, key = open_baseline(args.baseline, args.key)
    new_scan, changes = compare_to_baseline(payload, [args.baseline, args.key, args.log])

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


def cmd_gui(args):
    """Launch the PySide6 desktop graphical interface."""
    try:
        from .gui.app import launch_gui
    except ImportError as exc:
        raise ArgusError(f"PySide6 is required to run the GUI ({exc}).")
    return launch_gui(baseline=args.baseline, key=args.key, log=args.log, theme=args.theme)


def run(args):
    """Run the chosen command and turn every outcome into an exit code."""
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


def build_parser():
    """Build and return the Argus CLI argument parser."""
    parser = argparse.ArgumentParser(description="Argus: file integrity checker")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="create a new signed baseline")
    p_init.add_argument("directory", help="directory to scan")
    p_init.add_argument("--exclude", action="append", default=[], metavar="PATTERN",
                        help="name pattern to ignore (repeatable)")
    p_init.add_argument("--no-default-excludes", action="store_true",
                        help="do not include built-in exclusions for logs, temp files, and caches")
    p_init.set_defaults(func=cmd_init)

    p_check = sub.add_parser("check", help="compare against the baseline")
    p_check.set_defaults(func=cmd_check)

    p_update = sub.add_parser("update", help="review changes and accept them as the new baseline")
    p_update.add_argument("--yes", action="store_true", help="accept without asking")
    p_update.set_defaults(func=cmd_update)

    p_gui = sub.add_parser("gui", help="launch the desktop graphical interface")
    p_gui.add_argument("--theme", choices=("dark", "light"), default="dark", help="color theme")
    p_gui.set_defaults(func=cmd_gui)

    for p in (p_init, p_check, p_update, p_gui):
        p.add_argument("--baseline", default="baseline.json", help="baseline file path")
        p.add_argument("--key", default="argus.key", help="HMAC key file path")
        p.add_argument("--log", default="argus.log", help="log file path")

    return parser


def main(argv=None):
    """Parse CLI arguments, set up logging, and run the chosen command."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "gui":
        return run(args)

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
