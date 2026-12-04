# Argus — Required Fixes for Windows Compatibility

Based on [WINDOWS_TEST_REPORT.md](WINDOWS_TEST_REPORT.md) and an audit of the current codebase (`argus/` and `tests/`), below are the necessary fixes grouped into **application/runtime fixes** (`argus/`) and **test-suite portability fixes** (`tests/`).

---

## 1. Application & Runtime Fixes (`argus/`)

### 1.1 Prevent `file_record()` from following symlinks on Windows (and enforce binary mode)
- **File:** `argus/scanner.py` (`file_record`, lines 43–63)
- **Problems:**
  1. `os.O_NOFOLLOW` does not exist on Windows (`getattr(os, "O_NOFOLLOW", 0)` evaluates to `0`). Calling `file_record(symlink_path)` opens and hashes the symlink target instead of raising `OSError`, and leaves a TOCTOU window if a regular file is swapped with a symlink between `os.lstat()` and `os.open()`.
  2. `os.open(path, flags)` omits `os.O_BINARY`, which on Windows opens the file descriptor in C runtime text mode (`_O_TEXT`), risking `\r\n` → `\n` translation or truncation at `0x1A` (Ctrl-Z) on binary files.
- **Fix:**
  - Include `getattr(os, "O_BINARY", 0)` in `flags`.
  - Check `lstat = os.lstat(path)` before `os.open`, raise `OSError("symbolic links are not followed")` if `stat.S_ISLNK(lstat.st_mode)`, and verify `(lstat.st_dev, lstat.st_ino) == (before.st_dev, before.st_ino)` (when non-zero) after `os.fstat(f.fileno())`.

### 1.2 Prevent `scan()` from traversing Windows NTFS directory junctions
- **File:** `argus/scanner.py` (`make_record`, `scan`, lines 66–113)
- **Problem:** Windows directory junctions (`mklink /J`) report `S_ISDIR == True` and `S_ISLNK == False` under `os.lstat()`, while `os.path.isjunction(path)` is `True` (Python 3.12+). As a result, `scan()` enters junctions and hashes their target trees instead of treating them like links.
- **Fix:**
  - Add a helper `_is_junction(path)` using `getattr(os.path, "isjunction", lambda _p: False)` (plus optional `st_reparse_tag` check for Python < 3.12).
  - In `make_record()`, treat junctions like links (record `"type": "symlink"` with `os.readlink(path)`, or skip them explicitly) before the `S_ISDIR` branch.
  - In `scan()`, exclude junctions from `dirnames` traversal just like directory symlinks so `os.walk()` does not descend into them.

### 1.3 Fix misleading `"Protected (0600)"` key status in the GUI on Windows
- **Files:** `argus/gui/window.py` (`_refresh_key_warning`, lines 391–403), `argus/keys.py` (`key_permission_warning`, lines 34–45)
- **Problem:** `key_permission_warning()` returns `None` on `os.name == "nt"`. `_refresh_key_warning()` assumes `warning is None` + existing file means `"Protected (0600)"` (displayed in green), which misleads Windows users because `0600` POSIX permissions do not exist on NTFS and `icacls` ACLs are not checked. This also causes `TestMainWindowWorkflow.test_loose_key_permissions_show_warning` to fail on Windows.
- **Fix:**
  - Either keep `key_permission_warning()` returning `None` on Windows and update `_refresh_key_warning()` to check `os.name == "nt"` and display an accurate status (e.g., `"NTFS ACLs not verified — restrict access via icacls"` in warning/neutral style), **or** implement Windows ACL verification (via `icacls` / Windows security descriptors) inside `key_permission_warning()` so both CLI and GUI accurately warn when other users have read access to `argus.key`.

### 1.4 Make `is_unreadable()` and `skip_paths` separator- and case-safe
- **Files:** `argus/compare.py` (`is_unreadable`, lines 11–13), `argus/scanner.py` (`scan`, lines 87–96)
- **Problem:** `is_unreadable()` uses `path.startswith(u + os.sep)`, which fails on Windows when given forward-slash paths (`/r/locked/...`), mixed separators, or differing drive-letter/path casing. Likewise, `scan()` checks `str(path) in skip` without `os.path.normcase(...)`.
- **Fix:**
  - Normalize paths in `is_unreadable()` using `os.path.normcase(os.path.normpath(...))` (or `Path(p).as_posix()` / checking normalized separators) so prefix matching works consistently for both Windows and POSIX-style paths.
  - Normalize `skip` entries and `str(path)` with `os.path.normcase(...)` in `scan()`.

### 1.5 Handle `os.link()` restrictions in `save_baseline(..., overwrite=False)` and enforce UTF-8 encoding
- **Files:** `argus/baseline.py` (`save_baseline`, `load_baseline`, lines 38–56), `argus/keys.py` (`load_key`, line 24)
- **Problems:**
  1. `os.link(tmp, baseline_path)` fails with `PermissionError: [WinError 5]` in restricted Windows sandbox tokens and fails on FAT32/exFAT or network shares that disallow hard links.
  2. `os.fdopen(fd, "w")`, `open(baseline_path)`, and `Path(key_path).read_text()` use the OS locale encoding (`cp1252` on Windows) rather than `utf-8`.
- **Fix:**
  - Pass `encoding="utf-8"` explicitly in `save_baseline`, `load_baseline`, and `load_key`.
  - When `overwrite=False` and `os.link(tmp, baseline_path)` raises `PermissionError` or `OSError` (excluding `FileExistsError`), fall back to exclusive creation via `os.open(baseline_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)` so `init` still guarantees no-overwrite even on filesystems/tokens without hard-link support (or raises a clearer `ArgusError` if creation is genuinely denied).

---

## 2. Test Suite Portability Fixes (`tests/`)

Running `unittest` on Windows produced **14 errors** and **25 failures** in core/CLI tests (plus **1 failure** in `tests.test_gui`) due to Unix-specific test assumptions and missing optional `PySide6`:

| Category | Count | Affected Files / Tests | Required Fix |
|---|---:|---|---|
| Missing `PySide6` import | 1 error | `tests/test_gui.py` | Guard `PySide6` imports with `try/except ImportError` and raise `unittest.SkipTest("PySide6 is not installed")` (or `@unittest.skipIf`) so base-interpreter test discovery does not error. |
| Unix-only special files | 4 errors | `tests/test_scanner.py` (`test_file_record_refuses_fifo`, `test_fifo_is_skipped`, `test_unix_socket_is_skipped`), `tests/test_robustness.py` (`test_special_files_are_ignored_without_hanging`) | Decorate with `@unittest.skipUnless(hasattr(os, "mkfifo"), ...)` / `@unittest.skipUnless(hasattr(socket, "AF_UNIX"), ...)`. |
| Windows-disallowed filename chars | 6 errors | `tests/test_logging.py` (`test_hostile_names_cannot_forge_log_lines`), `tests/test_robustness.py` (`test_awkward_but_ordinary_names`, `test_carriage_return_in_name_cannot_overwrite_the_line`, `test_newline_in_file_name_cannot_forge_report_lines`, `test_terminal_escape_sequences_in_names_are_neutralised`), `tests/test_scanner.py` (`test_unusual_file_names`) | Filter invalid Windows filename characters on `os.name == "nt"` or catch `OSError` when creating test files and call `self.skipTest(...)` (splitting valid awkward names like spaces/dashes from OS-forbidden names like `\n`/`*`). |
| Undecodable byte filenames | 2 errors | `tests/test_scanner.py` (`test_undecodable_file_name`), `tests/test_robustness.py` (`test_undecodable_file_names`) | Catch `(OSError, UnicodeDecodeError)` on `open(raw, "w")` or skip on `os.name == "nt"`, where paths are UTF-16LE Unicode strings rather than arbitrary byte sequences. |
| Unix `chmod` mode bits (`0600`, `0640`, `0700`, `04755`) | 11 failures | `tests/test_baseline.py`, `tests/test_cli.py`, `tests/test_keys.py`, `tests/test_scanner.py`, `tests/test_cli_changes.py` | Skip POSIX-only mode assertions on `os.name == "nt"`, and add Windows-appropriate `os.chmod(..., stat.S_IREAD)` (`0o444` ↔ `0o666`) metadata-change coverage. |
| `os.chmod(path, 0)` unreadability assumptions | 8 failures | `tests/test_scanner.py` (`test_real_unreadable_file`, `test_real_unreadable_directory_is_reported`), `tests/test_robustness.py` (`TestRealPermissions`, all 6 tests) | Skip `os.chmod(..., 0)` unreadability tests when `os.name == "nt"` (Windows `chmod(0)` only sets read-only and does not block reads); keep mocked `PermissionError` tests active on all platforms. |
| Key permission warning checks | 1 error, 2 failures | `tests/test_keys.py` (`test_loose_permissions_give_a_warning`, `test_cli_prints_the_warning_on_stderr`), `tests/test_gui.py` (`test_loose_key_permissions_show_warning`) | Align with the §1.3 fix (either verify Windows-specific ACL warning behavior or skip POSIX `0o644` checks when `os.name == "nt"`). |
| Path separator & symlink escaping mismatches | 4 failures | `tests/test_formatting.py` (`test_safe_accepts_paths`), `tests/test_cli.py` (`test_root_given_through_a_symlink_is_resolved`), `tests/test_compare.py` (`test_is_unreadable_exact_and_inside`, `test_everything_inside_unreadable_directory_is_not_deleted`) | Compare `safe(Path("/a/b"))` against `repr(str(Path("/a/b")))` instead of hardcoded `'\\a\\b'`/`'/a/b'`, fix `is_unreadable()` per §1.4, and use `safe(self.tree)` in `test_root_given_through_a_symlink_is_resolved` (plus `skipTest` if symlink creation lacks Windows privilege). |
| Symlink refusal in `file_record()` | 1 failure | `tests/test_scanner.py` (`test_file_record_refuses_symlink`) | Resolved automatically once §1.1 is implemented (skip only if symlink creation itself fails due to missing Windows privilege). |

---

## 3. Recommended Order of Implementation

1. Fix `argus/scanner.py` (§1.1 `O_NOFOLLOW` symlink guard + `O_BINARY`, and §1.2 NTFS junction handling).
2. Fix `argus/compare.py` and `argus/scanner.py` (§1.4 `normcase` / separator-safe `is_unreadable` and `skip_paths`).
3. Fix `argus/gui/window.py` / `argus/keys.py` (§1.3 Windows key security status/warning).
4. Fix `argus/baseline.py` and `argus/keys.py` (§1.5 UTF-8 encoding and `os.link()` fallback for `overwrite=False`).
5. Update `tests/` (§2) and re-run both `python -m unittest -v` (without and with `PySide6`) on Windows and Linux.
