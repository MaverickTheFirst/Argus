"""Argus file integrity checker package."""

from .baseline import BASELINE_VERSION, canonical, load_baseline, save_baseline, sign
from .compare import META_FIELDS, compare_baseline, content_id, is_unreadable, meta_diffs
from .exceptions import ArgusError, BaselineExistsError, RootMissingError, TamperError
from .formatting import fmt, safe
from .keys import KEY_BYTES, create_key, key_permission_warning, load_key
from .models import Changes, InitResult
from .operations import accept_changes, compare_to_baseline, create_baseline, merge_excludes, open_baseline
from .scanner import DEFAULT_EXCLUDES, file_record, hash_stream, is_excluded, make_record, scan

__all__ = [
    "BASELINE_VERSION",
    "DEFAULT_EXCLUDES",
    "KEY_BYTES",
    "META_FIELDS",
    "ArgusError",
    "BaselineExistsError",
    "Changes",
    "InitResult",
    "RootMissingError",
    "TamperError",
    "accept_changes",
    "canonical",
    "compare_baseline",
    "compare_to_baseline",
    "content_id",
    "create_baseline",
    "create_key",
    "file_record",
    "fmt",
    "hash_stream",
    "is_excluded",
    "is_unreadable",
    "key_permission_warning",
    "load_baseline",
    "load_key",
    "make_record",
    "merge_excludes",
    "meta_diffs",
    "open_baseline",
    "safe",
    "save_baseline",
    "scan",
    "sign",
]
