# Argus — Windows Compatibility Test Report

**Test Date:** 2026-12-04  
**Environment:** Windows (`win32`), Python `3.14.3` (`C:\Users\deept\.local\bin\python3.14.exe`), NTFS filesystem  
**Scope:** Executed the `unittest` suite (core/CLI with system Python 3.14.3, and GUI via `uv run --no-project --python 3.14 --with PySide6`), end-to-end CLI smoke tests, native Windows Qt window launch verification, and Windows junction/symlink/permission checks. No source or test files were modified.

---

## Executive Summary

- **Core & CLI (`init`, `check`, `update`)**: Works on Windows for SHA-256 content hashing, detecting modified/added/deleted/renamed files, detecting Windows read-only attribute changes (`0666 -> 0444`), handling Unicode paths, HMAC-SHA256 signing and tamper detection, and writing UTF-8 UTC audit logs.
- **Core & CLI Test Suite (`python3.14 -m unittest -v`, without `PySide6`)**: Ran **273 tests** natively in **136.649s**:
  - **234 passed**
  - **25 failed**
  - **14 errors** (including `tests.test_gui`, which failed at import time because `PySide6` is not installed in the base interpreter)
- **GUI Test Suite (`uv run --no-project --python 3.14 --with PySide6 python -m unittest tests.test_gui -v`)**: Ran **19 tests** in **8.425s**:
  - **18 passed**
  - **1 failed** (`test_loose_key_permissions_show_warning`: `'WARNING:' not found in 'Protected (0600)'`)
- **Desktop GUI Runtime (`ArgusMainWindow`)**:
  - Without `PySide6`, `python3.14 -m argus gui` exits cleanly with code `2`: `Error: PySide6 is required to run the GUI (No module named 'PySide6').`
  - With `PySide6` on the native `windows` Qt QPA platform plugin (`app.platformName() == "windows"`), `ArgusMainWindow` opens, renders, and exits cleanly (`rc = 0`).

---

## 1. Windows Issues Identified in `argus/`

### 1.1 `file_record()` follows symlinks on Windows
- **Location:** `argus/scanner.py` (`file_record`, lines 43–50)
- **Cause:** Windows `os` does not define `O_NOFOLLOW`, so `getattr(os, "O_NOFOLLOW", 0)` evaluates to `0`. Calling `file_record(symlink_path)` opens and hashes the symlink's target rather than raising `OSError`.
- **Impact:** Normal `scan()` calls check `os.lstat()` first in `make_record()`, so symlinks discovered during traversal are not passed to `file_record()`. However, `file_record()` itself fails `test_file_record_refuses_symlink` and leaves a TOCTOU window if a regular file is replaced with a symlink between `os.lstat()` and `os.open()`.

### 1.2 `scan()` follows Windows directory junctions
- **Location:** `argus/scanner.py` (`make_record`, `scan`, lines 66–113)
- **Observed Behavior:** Tested against a directory junction created with `mklink /J`:
  - `stat.S_ISLNK(os.lstat(junc).st_mode)` → `False`
  - `stat.S_ISDIR(os.lstat(junc).st_mode)` → `True`
  - `os.path.islink(junc)` → `False`
  - `os.path.isjunction(junc)` → `True`
- **Impact:** `scan()` enters the junction and records files inside the target directory (matches the known limitation noted in `README.md`).

### 1.3 GUI reports `"Protected (0600)"` for `argus.key` on Windows
- **Location:** `argus/gui/window.py` (`_refresh_key_warning`, lines 391–403) and `argus/keys.py` (`key_permission_warning`, lines 34–37)
- **Cause:** `key_permission_warning()` returns `None` when `os.name == "nt"`. `_refresh_key_warning()` treats a `None` return value as meaning the key is secure (`elif os.path.exists(self.key_path):`), setting the label to `"Protected (0600)"` in green.
- **Impact:** Misleads Windows users into believing `argus.key` has owner-only `0600` protection when Windows does not enforce Unix mode bits (NTFS ACLs/permissions like `icacls` are not checked). Confirmed by running `tests/test_gui.py::TestMainWindowWorkflow::test_loose_key_permissions_show_warning` (lines 293–300), which fails on Windows with `AssertionError: 'WARNING:' not found in 'Protected (0600)'`.

### 1.4 `is_unreadable()` depends on `os.sep` (`\` on Windows)
- **Location:** `argus/compare.py` (`is_unreadable`, lines 11–13)
- **Cause:** Checks `path.startswith(u + os.sep)`. This works for native Windows paths (`C:\...`), but fails if POSIX forward-slash paths (`/r/locked/...`) are passed (e.g., in unit tests or mixed-separator inputs).

### 1.5 `os.link()` in `save_baseline(..., overwrite=False)` in restricted environments
- **Location:** `argus/baseline.py` (`save_baseline`, line 46)
- **Observed Behavior:**
  - Works natively on standard Windows NTFS.
  - Fails with `PermissionError: [WinError 5] Access is denied` inside restricted Windows sandbox tokens, causing `argus init` to exit with code `2`.
  - As documented in `README.md`, hard links are also unsupported on filesystems such as FAT/exFAT.

---

## 2. End-to-End CLI Smoke Tests (Windows NTFS)

Tested `python3.14 -m argus` directly against a temporary directory on Windows:

| Scenario | Command | Observed Exit Code | Result |
|---|---|---|---|
| Initialize baseline | `init <tree>` | `0` | Created `argus.key` and signed `baseline.json` (5 entries) |
| Clean verification | `check` | `0` | Printed `No changes detected.` |
| Read-only attribute toggle | `os.chmod(a.txt, S_IREAD)` + `check` | `1` | Detected `Metadata: ... mode: 0666 -> 0444` |
| Modify, add, delete Unicode (`ফাইল.txt`), rename | `check` | `1` | Summary: `1 modified, 1 added, 1 deleted, 1 renamed, 0 metadata, 0 unreadable.` |
| Accept changes | `update --yes` + `check` | `0` then `0` | Baseline updated and verified clean |
| UTF-8 audit log verification | Inspected `argus.log` | — | Contained UTC timestamps and `ফাইল.txt` |
| Default console output without `PYTHONIOENCODING` | `init` / `check` with `ফাইল.txt` | `0` / `1` | Emitted valid UTF-8 stdout without encoding errors |
| GUI launch without `PySide6` | `gui` | `2` | Printed `Error: PySide6 is required to run the GUI (No module named 'PySide6').` |

---

## 3. Full `unittest` Results (`python3.14 -m unittest -v`)

**Totals:** `Ran 273 tests in 136.649s` — **234 passed**, **25 failures**, **14 errors**.

### 3.1 Errors (14)

| Category | Count | Failing Tests | Details |
|---|---:|---|---|
| Missing `PySide6` | 1 | `tests.test_gui` (module import) | `ModuleNotFoundError: No module named 'PySide6'` |
| Unix-only special files | 4 | `test_file_record_refuses_fifo`, `test_fifo_is_skipped`, `test_unix_socket_is_skipped` (`tests/test_scanner.py`); `test_special_files_are_ignored_without_hanging` (`tests/test_robustness.py`) | `AttributeError: module 'os' has no attribute 'mkfifo'` and `AttributeError: module 'socket' has no attribute 'AF_UNIX'` |
| Windows-disallowed filename characters | 6 | `test_hostile_names_cannot_forge_log_lines` (`tests/test_logging.py`); `test_awkward_but_ordinary_names`, `test_carriage_return_in_name_cannot_overwrite_the_line`, `test_newline_in_file_name_cannot_forge_report_lines`, `test_terminal_escape_sequences_in_names_are_neutralised` (`tests/test_robustness.py`); `test_unusual_file_names` (`tests/test_scanner.py`) | Windows rejects characters like `\n`, `\r`, `\x1b`, and `*` in filenames (`OSError: [Errno 22] Invalid argument` / `[WinError 123]`) |
| Undecodable byte filenames | 2 | `test_undecodable_file_names` (`tests/test_robustness.py`); `test_undecodable_file_name` (`tests/test_scanner.py`) | `open(b"...\xff...", "w")` raises `UnicodeDecodeError` on Windows |
| Key permission warning skipped on Windows | 1 | `test_loose_permissions_give_a_warning` (`tests/test_keys.py`) | `TypeError: argument of type 'NoneType' is not a container or iterable` (`key_permission_warning()` returns `None` on `nt`) |

### 3.2 Failures (25)

| Category | Count | Failing Tests | Details |
|---|---:|---|---|
| Unix `chmod` mode bits not supported on Windows | 11 | `test_saved_file_is_private_and_leaves_no_temp_files` (`tests/test_baseline.py`); `test_init_creates_private_baseline_and_key` (`tests/test_cli.py`); `test_create_key_properties` (`tests/test_keys.py`); `test_file_record_fields`, `test_permission_bits_recorded_including_setuid` (`tests/test_scanner.py`); `test_chmod_is_a_metadata_change`, `test_chmod_back_restores_clean_state`, `test_directory_permission_change`, `test_many_changes_at_once_are_all_counted`, `test_rename_plus_chmod_shows_both`, `test_setuid_bit_is_detected` (`tests/test_cli_changes.py`) | Windows `os.chmod()` only toggles the read-only attribute (`0o444` vs `0o666`), not `0o600`, `0o640`, `0o700`, or `0o4755` |
| `os.chmod(path, 0)` does not block reads/writes on Windows | 8 | `test_real_unreadable_file`, `test_real_unreadable_directory_is_reported` (`tests/test_scanner.py`); all 6 tests in `TestRealPermissions` (`tests/test_robustness.py`) | Removing Unix mode bits with `os.chmod(path, 0)` only sets read-only; files and directories remain readable and directory creation succeeds |
| Key permission warning skipped on Windows | 1 | `test_cli_prints_the_warning_on_stderr` (`tests/test_keys.py`) | Expects `"WARNING"` on stderr after `os.chmod(key, 0o644)`, but `key_permission_warning()` returns `None` on Windows |
| `file_record()` follows symlinks on Windows | 1 | `test_file_record_refuses_symlink` (`tests/test_scanner.py`) | `OSError` not raised because `os.O_NOFOLLOW` is absent on Windows |
| Path separator / escaping mismatches in tests | 4 | `test_root_given_through_a_symlink_is_resolved` (`tests/test_cli.py`); `test_safe_accepts_paths` (`tests/test_formatting.py`); `test_is_unreadable_exact_and_inside`, `test_everything_inside_unreadable_directory_is_not_deleted` (`tests/test_compare.py`) | Backslash vs forward-slash expectations (`Path("/a/b")` → `\\a\\b`; `safe(self.tree)` escapes `\` as `\\`; `is_unreadable()` uses `os.sep`) |

---

## 4. GUI Test Results (`tests.test_gui` with `PySide6`)

Executed via ephemeral `uv` environment (`uv run --no-project --python 3.14 --with PySide6 python -m unittest tests.test_gui -v`):

**Totals:** `Ran 19 tests in 8.425s` — **18 passed**, **1 failed**.

### Passed (18)
- `TestChangesWidget` (4/4): `test_clean_changes_banner_and_empty_table`, `test_hostile_newlines_are_quoted_in_table`, `test_populates_all_categories_and_filters`, `test_unreadable_only_shows_warning_banner`
- `TestInitDialog` (3/3): `test_exclusion_add_deduplicates_and_removes`, `test_invalid_directory_warns_and_stays_open`, `test_valid_directory_returns_values`
- `TestLogViewerWidget` (2/2): `test_filters_by_level_and_search`, `test_missing_log_file_message`
- `TestMainWindowWorkflow` (9/10): `test_exclusions_more_link_expands_and_collapses`, `test_init_check_detect_and_update_workflow`, `test_initial_state_without_baseline`, `test_log_file_and_dynamic_files_inside_tree_are_not_reported`, `test_sidebar_headers_are_single_line_and_left_aligned`, `test_tampered_baseline_triggers_alert`, `test_toggle_fullscreen_shortcut_helper`, `test_toggle_light_and_dark_themes`, `test_window_remembers_fullscreen_maximized_and_windowed_modes`

### Failed (1)
- `TestMainWindowWorkflow.test_loose_key_permissions_show_warning`:
  - `AssertionError: 'WARNING:' not found in 'Protected (0600)'`
  - Caused by `key_permission_warning()` returning `None` on Windows (`os.name == "nt"`), making `_refresh_key_warning()` display `"Protected (0600)"`.

### Native Windows Qt Backend Check
- Launched `ArgusMainWindow` with `PySide6` without `QT_QPA_PLATFORM=offscreen` (`platformName() == "windows"`), showed the window, and closed via `QTimer`: exited cleanly with return code `0`.

---

## 5. Note on Restricted Windows Sandbox Execution

When running the test suite inside the restricted Windows sandbox token (before running natively), **191 tests** failed/errored specifically due to `os.link()` in `argus/baseline.py` raising `PermissionError: [WinError 5] Access is denied`. Running the same command natively outside the sandbox confirmed that `os.link()` works on standard Windows NTFS.
