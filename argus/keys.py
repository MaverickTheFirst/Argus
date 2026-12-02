"""HMAC key creation, loading, and permission checks."""

import os
import stat
from pathlib import Path

from .exceptions import ArgusError

KEY_BYTES = 32


def create_key(key_path):
    """Create a new random key file readable only by its owner. Fails if it already exists."""
    key = os.urandom(KEY_BYTES)
    fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(key.hex() + "\n")
    return key


def load_key(key_path):
    """Load the HMAC key from a file of hex characters."""
    try:
        key = bytes.fromhex(Path(key_path).read_text().strip())
    except FileNotFoundError:
        raise ArgusError(f"Key file {key_path} not found. 'init' creates it.")
    except ValueError:
        raise ArgusError(f"Key file {key_path} is not valid (expected hexadecimal text).")
    if len(key) < KEY_BYTES:
        raise ArgusError(f"Key file {key_path} is too short (need {KEY_BYTES} bytes).")
    return key


def key_permission_warning(key_path):
    """Return a warning if other users can access the key file, otherwise None."""
    if os.name == "nt":
        return None
    try:
        mode = stat.S_IMODE(os.stat(key_path).st_mode)
    except OSError:
        return None
    if mode & 0o077:
        return (f"key file {key_path} is accessible to other users "
                f"(mode {mode:04o}). Run: chmod 600 {key_path}")
    return None
