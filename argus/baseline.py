"""Baseline serialization, HMAC-SHA256 signing, atomic persistence, and verification."""

import hashlib
import hmac
import json
import os
import tempfile
from pathlib import Path

from .exceptions import ArgusError, TamperError

BASELINE_VERSION = 2


def canonical(payload):
    """Serialise the payload the same way every time so its signature is reproducible."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign(payload, key):
    """Return the HMAC-SHA256 hex digest of the canonical payload."""
    return hmac.new(key, canonical(payload), hashlib.sha256).hexdigest()


def save_baseline(files, baseline_path, root, exclude, key, overwrite=True):
    """Sign the baseline and save it atomically; overwrite=False fails if it already exists."""
    payload = {
        "version": BASELINE_VERSION,
        "root": str(Path(root).resolve()),
        "exclude": list(exclude),
        "files": files,
    }
    document = {"hmac": sign(payload, key), "payload": payload}

    directory = os.path.dirname(os.path.abspath(baseline_path))
    # write to a temporary file first, then swap it in so a crash never leaves a half-written baseline
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".argus-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(document, f, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        if overwrite:
            os.replace(tmp, baseline_path)
        else:
            os.link(tmp, baseline_path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def load_baseline(baseline_path, key):
    """Load a baseline, verify its HMAC signature and structure, and return the payload."""
    try:
        with open(baseline_path) as f:
            document = json.load(f)
    except FileNotFoundError:
        raise ArgusError(f"No baseline at {baseline_path}. Run 'init' first.")
    except ValueError:
        raise TamperError(f"{baseline_path} is not valid JSON; it is corrupted or was edited.")

    if isinstance(document, dict) and document.get("version") == 1:
        raise ArgusError("This baseline uses the old unsigned format. Delete it and run 'init' again.")
    if (not isinstance(document, dict) or set(document) != {"hmac", "payload"}
            or not isinstance(document["hmac"], str) or not isinstance(document["payload"], dict)):
        raise TamperError(f"{baseline_path} is not a valid signed baseline.")

    payload = document["payload"]
    expected = sign(payload, key)
    if not hmac.compare_digest(document["hmac"].encode("utf-8"), expected.encode("utf-8")):
        raise TamperError("Baseline authentication FAILED: the file was modified, or a "
                          "different key is being used. Do not trust this baseline.")

    if (payload.get("version") != BASELINE_VERSION
            or not isinstance(payload.get("root"), str)
            or not isinstance(payload.get("exclude"), list)
            or not isinstance(payload.get("files"), dict)):
        raise ArgusError("Baseline has an unexpected structure. Delete it and run 'init' again.")
    return payload
