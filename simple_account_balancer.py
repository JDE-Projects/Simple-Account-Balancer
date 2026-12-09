"""
Simple Account Balancer, a checkbook-register style balance tracker.

JDE-Projects "Simple X Tool": Python 3 + PySide6/pywebview, single-file UI.
The register is the source of truth for "how much money do I actually have."
All money is stored and computed as integer cents; never floats.

Features: a multi-account register with add/edit/delete and a rolling
balance that recalculates for out-of-order entry, an on-demand Compare view
with a discrepancy finder, CSV export, an autopay catalog of recurring rules
that posts real transactions at launch, and SQLite storage with rolling
backups (relocatable backup folder, in-app restore with a pre-restore
safety copy) plus a schema version guard against databases written by a
newer build.
"""
import ctypes
import ctypes.wintypes as wintypes
import os
import shlex
import sys

from app import config, db, paths, platform_win, utils
from app.api import Api
from app.services import autopays, backup, restore
from app import startup

import webview

APP_VERSION = "1.12.0"

def _is_remote_debugging_switch(token):
    # Chromium on Windows accepts "--", "-" or "/" before a switch name and
    # ignores its case, so every spelling is matched.
    for prefix in ("--", "-", "/"):
        if token.startswith(prefix):
            return token[len(prefix):].lower().startswith("remote-debugging-")
    return False


def _drop_remote_debugging(tokens):
    """Return tokens without remote-debugging switches, including a value
    given as the following token (--remote-debugging-port 9222)."""
    kept = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        index += 1
        if _is_remote_debugging_switch(token):
            if "=" not in token and index < len(tokens) and not tokens[index].startswith(("-", "/")):
                index += 1
        else:
            kept.append(token)
    return kept


def strip_remote_debugging(environ, argv, frozen):
    """Remove Qt remote-debugging controls from frozen application launches,
    so the built app never opens Qt's remote-control port. Source runs are
    left alone: the real-window smoke check depends on that port."""
    if not frozen:
        return

    environ.pop("QTWEBENGINE_REMOTE_DEBUGGING", None)

    flags = environ.get("QTWEBENGINE_CHROMIUM_FLAGS")
    if flags is not None:
        try:
            lexer = shlex.shlex(flags, posix=False)
            lexer.whitespace_split = True
            tokens = list(lexer)
        except ValueError:
            # Unbalanced quote: split on spaces rather than fail at startup.
            tokens = flags.split()
        kept = _drop_remote_debugging(tokens)
        if kept:
            environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(kept)
        else:
            del environ["QTWEBENGINE_CHROMIUM_FLAGS"]

    argv[1:] = _drop_remote_debugging(argv[1:])


def _is_disable_gpu_switch(token):
    for prefix in ("--", "-", "/"):
        if token.startswith(prefix):
            return token[len(prefix):].lower() == "disable-gpu"
    return False


def use_software_drawing(environ):
    """Make the built-in browser draw in software rather than on the graphics
    card. Graphics-card drawing makes typed characters vanish and the
    register flash on some NVIDIA desktops. Flags the user already set are
    kept as written."""
    flags = environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if any(_is_disable_gpu_switch(token) for token in flags.split()):
        return
    environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f"{flags} --disable-gpu".strip()


APP_TITLE = "Simple Account Balancer"
MUTEX_NAME = "JDE_SimpleAccountBalancer_SingleInstance"
ERROR_ALREADY_EXISTS = 183
MB_ICONERROR = 0x10
MB_ICONINFORMATION = 0x40

_mutex_handle = None   # module-level: must live for the process lifetime


def _acquire_single_instance(mutex_name: str) -> bool:
    """True if this is the only copy, False if another copy holds the lock.
    Raises OSError if Windows cannot create the lock at all.

    Session-local (no "Global\\" prefix): each Windows session (e.g. RDP,
    fast user switching) gets its own copy instead of colliding across users.
    """
    global _mutex_handle
    # use_last_error=True: ctypes.windll's GetLastError() can be clobbered
    # by ctypes-internal calls, so read the error via ctypes.get_last_error().
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, False, mutex_name)
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    _mutex_handle = handle
    return error != ERROR_ALREADY_EXISTS


def _newer_backups_note(count):
    if not count:
        return ""
    return (
        f" {count} newer backup{'s' if count != 1 else ''} could not be used "
        "because a newer version of the app made them. Updating the app would allow using them."
    )


def _recover_damaged_database(api, db_path, folders):
    """Restore the newest good backup over a damaged database, at most once
    per launch, and return the new startup result (None means stop). Only
    called after ensure_single_instance, so no other copy has the file open."""
    full_path, timestamp, newer_version_count = restore._find_launch_restore_backup(api, folders)
    if full_path is None:
        platform_win._show_damaged_db_error(
            folders, "No usable backup was found." + _newer_backups_note(newer_version_count)
        )
        return None

    kept_path, error = restore.restore_damaged_database(api, full_path, db_path)
    if error:
        platform_win._show_damaged_db_error(folders, error)
        return None

    backup_time = restore._format_launch_backup_timestamp(timestamp)
    api._log(f"Launch restored damaged database from {os.path.basename(full_path)}")
    api._add_backup_notice(
        "Your data file was damaged, so it was restored from the backup of "
        f"{backup_time}. Changes made after that backup were lost. The damaged file was "
        f"kept in the app folder as {os.path.basename(kept_path)}."
        + _newer_backups_note(newer_version_count)
    )
    return startup.prepare_database(api, db_path)


def _is_app_window_class(class_name: str) -> bool:
    # The Qt window's class is "Qt<version>QWindowIcon", e.g. Qt6112QWindowIcon.
    # Checking it stops a File Explorer window for a folder with the same name
    # from being taken for the app.
    return class_name.startswith("Qt") and class_name.endswith("QWindowIcon")


def _focus_existing_window(app_title: str) -> bool:
    """Bring the running copy's window to the front. True if it was found."""
    try:
        user32 = ctypes.windll.user32
        found = {"hwnd": None}
        enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def _enum_proc(hwnd, lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length == 0:
                return True
            title = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, title, length + 1)
            # Exact match only: a prefix match could hit an unrelated window.
            if title.value != app_title:
                return True
            cls = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cls, 256)
            if not _is_app_window_class(cls.value):
                return True
            found["hwnd"] = hwnd
            return False   # stop enumerating, match found

        user32.EnumWindows(enum_proc_type(_enum_proc), 0)
        hwnd = found["hwnd"]
        if not hwnd:
            return False
        SW_RESTORE = 9
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _show_message(app_title: str, text: str, icon: int) -> None:
    # Native message box only: runs before pywebview/Qt exists. If even this
    # fails there is nowhere left to report it; the caller still exits.
    try:
        ctypes.windll.user32.MessageBoxW(None, text, app_title, icon)
    except Exception:
        pass


def ensure_single_instance(app_title: str = APP_TITLE, mutex_name: str = MUTEX_NAME) -> None:
    """Return only if this is the only running copy; otherwise exit. A second
    copy would share the database and settings, so it never starts."""
    try:
        first = _acquire_single_instance(mutex_name)
    except Exception as e:
        _show_message(
            app_title,
            f"{app_title} could not check whether it is already running, so it "
            f"will not start.\n\nTry opening it again. If this keeps happening, "
            f"restart Windows.\n\nDetails: {e}",
            MB_ICONERROR)
        sys.exit(1)
    if first:
        return
    if not _focus_existing_window(app_title):
        # The window can be missing for a moment while the other copy starts.
        _show_message(app_title, f"{app_title} is already running.", MB_ICONINFORMATION)
    sys.exit(0)


def main():
    # Stops Qt's shader cache from leaving an empty
    # %LOCALAPPDATA%\<exe name>\cache\qtpipelinecache-* folder behind that
    # the uninstaller never removes. Must be set before the window is created.
    os.environ.setdefault("QT_DISABLE_SHADER_DISK_CACHE", "1")
    strip_remote_debugging(os.environ, sys.argv, getattr(sys, "frozen", False))
    use_software_drawing(os.environ)

    # Use the Windows certificate store for TLS instead of the bundled CA list,
    # so antivirus/network filters that inject their own root cert (common on
    # managed laptops) don't break the GitHub update check. Runs before the
    # Api object exists, so there's no logger yet to record a fallback; if
    # truststore is missing or fails, urllib silently keeps using its default
    # bundled CA list instead.
    try:
        import truststore
        truststore.inject_into_ssl()
    except Exception:
        pass

    ensure_single_instance()

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "JDEProjects.SimpleAccountBalancer"
            )
        except Exception:
            pass

    folder = paths.app_dir()
    if not utils._writable_check(folder):
        platform_win._show_write_error(folder)
        sys.exit(1)

    db_path = os.path.join(folder, config.DB_FILENAME)
    api = Api(APP_VERSION)
    api.set_db_path(db_path)
    api._debug_log.prune()
    removed_restore_count, stale_restore_failures = restore._remove_stale_restore_files(folder)
    if removed_restore_count:
        api._log(f"Launch cleanup removed {removed_restore_count} stale restore file(s) in the app folder")
    if stale_restore_failures:
        api._log(
            f"Launch cleanup couldn't delete {len(stale_restore_failures)} stale restore file(s): "
            f"{', '.join(stale_restore_failures)}"
        )
        cleanup_msg = "A temporary restore file from an earlier session couldn't be deleted."
        api._add_backup_notice(cleanup_msg)
    startup_result = startup.prepare_database(api, db_path)
    if startup_result.outcome == "damaged":
        startup_result = _recover_damaged_database(
            api, db_path, startup_result.folders
        )
        if startup_result is None:
            sys.exit(1)
        if startup_result.outcome == "damaged":
            platform_win._show_damaged_db_error(startup_result.folders)
            sys.exit(1)
    if startup_result.outcome == "unavailable":
        platform_win._show_db_unavailable_error()
        sys.exit(1)
    if startup_result.outcome == "upgrade_blocked":
        platform_win._show_upgrade_blocked_error(startup_result.folders[0])
        sys.exit(1)

    try:
        conn = db.open_db(db_path)
    except db.NewerSchemaError:
        platform_win._show_newer_schema_error()
        sys.exit(1)
    except Exception as error:
        api._log(f"Database open failed: {utils.describe_error(error)}")
        platform_win._show_db_unavailable_error()
        sys.exit(1)

    api.set_conn(conn)

    # post_due_autopays already commits/rolls back internally; this guard is
    # belt and suspenders so a posting failure can never block launch.
    try:
        api.post_due_autopays()
    except Exception as e:
        api._log(f"post_due_autopays call failed: {utils.describe_error(e)}")
        api._set_autopay_notice(autopays._AUTOPAY_POST_FAILED_MESSAGE, is_error=True)

    win = webview.create_window(
        APP_TITLE,
        url=paths.resource_path("simple_account_balancer-UI.html"),
        js_api=api,
        width=1150,
        height=760,
        min_size=(config.MIN_WINDOW_W, config.MIN_WINDOW_H),
        background_color="#0a0e14",
    )
    api.set_window(win)
    win.events.shown += lambda: platform_win._restore_geometry(win)

    def _on_window_closing():
        platform_win._save_geometry(win)
        return True

    win.events.closing += _on_window_closing
    try:
        webview.start(gui="qt", icon=paths.resource_path("simple_account_balancer.png"))
    except TypeError:
        webview.start(gui="qt")

    # The window is gone, so debug log warnings from here on must not try to
    # reach it.
    api.set_window(None)

    # api._conn may no longer be the connection opened above (restore_backup
    # swaps in a new one mid-session), so close through the Api, not a stale
    # local variable.
    api.close_conn()

    # Exit backup runs when the database has accounts. Guarded so a backup
    # failure here can never block shutdown.
    try:
        if os.path.exists(db_path) and startup.exit_backup_needed(api, db_path):
            ok, used_fallback, actual_dir, prune_failed, cleanup_failed = (
                backup._run_backup_with_fallback(db_path)
            )
            folder_kind = "the fallback folder" if used_fallback else "the backup folder"
            if ok:
                api._log(f"Exit backup created in {folder_kind}")
            else:
                api._log(f"Exit backup failed, tried {folder_kind}")
            backup._log_cleanup_failures(api, "Exit", cleanup_failed)
            # Failure wins over the fallback notice: a fallback that then
            # failed to write must not report that the backup was saved.
            if not ok:
                platform_win._show_backup_failed_notice(actual_dir)
            elif used_fallback:
                platform_win._show_backup_fallback_notice(actual_dir)
            if ok and prune_failed:
                api._log(f"Exit prune couldn't delete {len(prune_failed)} file(s) in {folder_kind}")
                platform_win._show_prune_failed_notice(len(prune_failed), actual_dir)
    except Exception:
        pass


if __name__ == "__main__":
    main()
