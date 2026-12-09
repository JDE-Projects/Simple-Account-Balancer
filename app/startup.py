"""Database recovery and launch-backup orchestration."""

import os
from dataclasses import dataclass

from app import config, db, prefs, utils
from app.services import backup


@dataclass
class StartupResult:
    """The database preparation outcome needed by the launch entry point."""

    outcome: str
    folders: list[str]


def exit_backup_needed(api, db_path: str) -> bool:
    """Return whether an exit backup should be taken without blocking shutdown."""
    try:
        conn = db._readonly_connection(db_path)
        try:
            has_accounts = db.has_accounts(conn)
        finally:
            conn.close()
    except Exception as error:
        api._log(f"Exit backup account check failed: {type(error).__name__}")
        return True
    if not has_accounts:
        api._log("Exit backup skipped: no accounts yet")
        return False
    return True


def prepare_database(api, db_path: str) -> StartupResult:
    """Recover, check, and snapshot an existing database before open_db."""
    backup.migrate_backup_folder(api)
    if not os.path.exists(db_path):
        return StartupResult("continue", [])

    recovery = db.recover_and_check(db_path)
    if recovery.status == "damaged":
        api._log(f"Launch database check failed: {recovery.detail}")
        folders = [backup.backups_dir()]
        old_folder = prefs.load_prefs().get("backup_folder")
        if isinstance(old_folder, str) and old_folder:
            folders.append(old_folder)
        return StartupResult("damaged", folders)
    if recovery.status == "unavailable":
        api._log(f"Launch database unavailable: {recovery.detail}")
        return StartupResult("unavailable", [])
    if recovery.status == "empty":
        # Nothing to protect, so no backup: open_db sets the file up.
        api._log(f"Launch database check: {recovery.detail}")
        return StartupResult("continue", [])

    try:
        try:
            if not db.has_accounts(recovery.conn):
                api._log("Launch backup skipped: no accounts yet")
                return StartupResult("continue", [])
        except Exception as error:
            api._log(f"Launch backup account check failed: {type(error).__name__}")
        # Launch backup precedes open_db after recovery, so it remains a
        # pre-migration snapshot while SQLite has already resolved any hot journal.
        ok, actual_dir, prune_failed, cleanup_failed = backup._run_automatic_backup(
            db_path, source_conn=recovery.conn
        )
    finally:
        recovery.conn.close()

    if ok:
        api._log("Launch backup created in the backup folder")
    else:
        api._log("Launch backup failed, tried the backup folder")
    backup._log_cleanup_failures(api, "Launch", cleanup_failed)
    if not ok:
        api._add_backup_notice(f"Today's backup couldn't be saved. Tried to write it to {actual_dir}.")
    if ok and prune_failed:
        api._log(f"Launch prune couldn't delete {len(prune_failed)} file(s) in the backup folder")
        api._add_backup_notice(utils._prune_failed_message(len(prune_failed)))
    if not ok and recovery.version < config.SCHEMA_VERSION:
        return StartupResult("upgrade_blocked", [actual_dir])
    return StartupResult("continue", [])
