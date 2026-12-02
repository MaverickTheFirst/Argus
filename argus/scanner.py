"""Filesystem walking, exclusion matching, and file/metadata recording."""

import fnmatch
import hashlib
import os
import stat
from pathlib import Path

DEFAULT_EXCLUDES = (
    "*.log",
    "*.tmp",
    "*.temp",
    "*.swp",
    "*.swo",
    "*~",
    "*.pyc",
    "*.pyo",
    "__pycache__",
    ".cache",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".sass-cache",
    ".parcel-cache",
    ".DS_Store",
    "Thumbs.db",
)


def is_excluded(name, patterns):
    """Return True if a file or folder name matches any exclusion pattern."""
    return any(fnmatch.fnmatch(name, pat) for pat in patterns)


def hash_stream(f):
    """Return the SHA-256 hex digest of an open binary file, read in 64 KB chunks."""
    sha = hashlib.sha256()
    while chunk := f.read(65536):
        sha.update(chunk)
    return sha.hexdigest()


def file_record(path):
    """Hash and describe one regular file using a single open file so hash and metadata agree."""
    # O_NOFOLLOW refuses symlinks and O_NONBLOCK stops a swapped-in named pipe from hanging us
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as f:
        before = os.fstat(f.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise OSError("not a regular file")
        digest = hash_stream(f)
        after = os.fstat(f.fileno())
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise OSError("file changed while it was being read")
    return {
        "type": "file",
        "sha256": digest,
        "size": before.st_size,
        "mode": stat.S_IMODE(before.st_mode),
        "uid": before.st_uid,
        "gid": before.st_gid,
        "mtime": before.st_mtime,
    }


def make_record(path):
    """Describe a file, symlink, or directory. Returns None for sockets, pipes, and devices."""
    st = os.lstat(path)
    common = {
        "mode": stat.S_IMODE(st.st_mode),
        "uid": st.st_uid,
        "gid": st.st_gid,
        "mtime": st.st_mtime,
    }
    if stat.S_ISLNK(st.st_mode):
        return {"type": "symlink", "target": os.readlink(path), **common}
    if stat.S_ISDIR(st.st_mode):
        return {"type": "dir", **common}
    if stat.S_ISREG(st.st_mode):
        return file_record(path)
    return None


def scan(root, exclude=(), skip_paths=()):
    """Walk a directory tree without following symlinks and return (records, unreadable)."""
    root = Path(root).resolve()
    skip = {str(Path(p).resolve()) for p in skip_paths}
    # unreadable maps each path we could not read to the reason, so callers can report it
    records, unreadable = {}, {}

    def on_walk_error(err):
        unreadable[str(err.filename)] = err.strerror or str(err)

    def add(path):
        if str(path) in skip:
            return
        try:
            record = make_record(path)
        except OSError as e:
            unreadable[str(path)] = e.strerror or str(e)
            return
        if record is not None:
            records[str(path)] = record

    for dirpath, dirnames, filenames in os.walk(root, onerror=on_walk_error):
        dirnames[:] = sorted(d for d in dirnames if not is_excluded(d, exclude))
        dirpath = Path(dirpath)
        add(dirpath)
        links = [d for d in dirnames if (dirpath / d).is_symlink()]
        for name in sorted(filenames + links):
            if not is_excluded(name, exclude):
                add(dirpath / name)
    return records, unreadable
