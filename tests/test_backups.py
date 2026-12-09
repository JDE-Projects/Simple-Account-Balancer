"""Tests for the backup-file helpers, timestamp parsing, and pruning. All file operations happen inside tmp_path; nothing
here touches a real backups/ folder."""
import datetime
import os
import shutil
import sqlite3

from app import config, db as app_db, paths, prefs, utils
import app.services.backup as sab
from app.api import Api
from app.services import restore
from app.services.backup import (
    _list_backup_files,
    _parse_backup_timestamp,
    _prune_backups,
    _prune_prerestore_backups,
    _make_backup,
    _make_prerestore_backup,
    _run_automatic_backup,
)


class _SaveDialogWindow:
    def __init__(self, path):
        self.path = path
        self.kwargs = None

    def create_file_dialog(self, *args, **kwargs):
        self.kwargs = kwargs
        return self.path


def _backup_copy_api(tmp_path, destination):
    db_path = tmp_path / "live.db"
    api = Api("test")
    api.set_conn(app_db.open_db(str(db_path)))
    api.set_db_path(str(db_path))
    api.set_window(_SaveDialogWindow(destination))
    return api, db_path


def _table_rows(path, table):
    conn = sqlite3.connect(path)
    try:
        return conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
    finally:
        conn.close()


# --- manually saved backup copies ---------------------------------------------

def test_save_backup_copy_matches_live_data(tmp_path):
    destination_dir = tmp_path / "out"
    destination_dir.mkdir()
    destination = destination_dir / "SAB_Backup_01012026.db"
    api, db_path = _backup_copy_api(tmp_path, str(destination))
    account = api.create_account("Checking", "100.00", "2024-01-01")["account"]
    assert api.add_category("Household")["ok"] is True
    assert api.add_transaction(
        account["id"], "2024-01-02", "Store", "Household", "", "12.34", "withdraw"
    )["ok"] is True
    assert api.add_autopay(
        account["id"], "Rent", "Household", "", "500.00", "withdraw",
        "2099-01-01", "2099-01-02",
    )["ok"] is True

    result = api.save_backup_copy()

    assert result == {"ok": True, "path": str(destination)}
    assert destination.exists()
    assert restore._check_backup(str(destination)) is None
    for table in ("accounts", "categories", "transactions", "autopays"):
        assert _table_rows(db_path, table) == _table_rows(destination, table)
    assert not list(destination_dir.glob(".balancer_*"))
    assert not list(tmp_path.glob(".balancer_*"))
    api.close_conn()


def test_save_backup_copy_empty_database_succeeds(tmp_path):
    destination = tmp_path / "out.db"
    api, _ = _backup_copy_api(tmp_path, str(destination))

    assert api.save_backup_copy() == {"ok": True, "path": str(destination)}
    assert restore._check_backup(str(destination)) is None
    api.close_conn()


def test_save_backup_copy_cancel_writes_nothing(tmp_path):
    api, _ = _backup_copy_api(tmp_path, None)

    assert api.save_backup_copy() == {"ok": True, "cancelled": True}
    assert [path.name for path in tmp_path.iterdir()] == ["live.db"]
    api.close_conn()


def test_save_backup_copy_appended_extension_refuses_existing_file(tmp_path):
    selected = tmp_path / "backup"
    existing = tmp_path / "backup.db"
    existing.write_bytes(b"keep this")
    api, _ = _backup_copy_api(tmp_path, str(selected))

    assert api.save_backup_copy() == {
        "ok": False,
        "error": "A file with that name already exists. Choose a different name.",
    }
    assert existing.read_bytes() == b"keep this"
    api.close_conn()


def test_save_backup_copy_refuses_live_database_path(tmp_path):
    live_path = tmp_path / "live.db"
    api, _ = _backup_copy_api(tmp_path, str(live_path))
    original = live_path.read_bytes()

    assert api.save_backup_copy() == {"ok": False, "error": "Choose a different place to save the backup."}
    assert live_path.read_bytes() == original
    api.close_conn()


def test_save_backup_copy_unwritable_destination(tmp_path, monkeypatch):
    destination = tmp_path / "out" / "backup.db"
    api, _ = _backup_copy_api(tmp_path, str(destination))
    monkeypatch.setattr(sab.shutil, "copyfile", lambda *args: (_ for _ in ()).throw(PermissionError()))

    assert api.save_backup_copy() == {"ok": False, "error": "Couldn't save the backup."}
    assert not list(tmp_path.glob(".balancer_*"))
    assert not (tmp_path / "out").exists()
    api.close_conn()


def test_save_backup_copy_failed_check_keeps_existing_file(tmp_path, monkeypatch):
    destination = tmp_path / "backup.db"
    destination.write_bytes(b"existing")
    api, _ = _backup_copy_api(tmp_path, str(destination))
    real_check = sab.restore._check_backup
    calls = []

    def reject_candidate(path):
        calls.append(path)
        return "bad" if ".balancer_backup_candidate_" in path else real_check(path)

    monkeypatch.setattr(sab.restore, "_check_backup", reject_candidate)

    assert api.save_backup_copy() == {"ok": False, "error": "Couldn't save the backup."}
    assert destination.read_bytes() == b"existing"
    assert not list(tmp_path.glob(".balancer_backup_candidate_*"))
    api.close_conn()


def test_save_backup_copy_replace_failure_keeps_existing_file(tmp_path, monkeypatch):
    destination = tmp_path / "backup.db"
    destination.write_bytes(b"existing")
    api, _ = _backup_copy_api(tmp_path, str(destination))
    monkeypatch.setattr(sab.os, "replace", lambda *args: (_ for _ in ()).throw(PermissionError()))

    assert api.save_backup_copy() == {"ok": False, "error": "Couldn't save the backup."}
    assert destination.read_bytes() == b"existing"
    assert not list(tmp_path.glob(".balancer_backup_candidate_*"))
    api.close_conn()


def test_save_backup_copy_reports_cleanup_failure(tmp_path, monkeypatch):
    destination = tmp_path / "backup.db"
    api, _ = _backup_copy_api(tmp_path, str(destination))
    monkeypatch.setattr(sab.db, "_remove_db_artifacts", lambda path: [f"{path}: PermissionError"])

    result = api.save_backup_copy()

    assert result["ok"] is True
    assert result["cleanup_warning"] == (
        "A temporary backup file couldn't be removed from the app's data folder. "
        "You can delete it yourself."
    )
    api.close_conn()


def test_save_backup_copy_no_connection(tmp_path):
    destination = tmp_path / "backup.db"
    api = Api("test")
    api.set_db_path(str(tmp_path / "live.db"))
    api.set_window(_SaveDialogWindow(str(destination)))

    assert api.save_backup_copy() == {
        "ok": False,
        "error": "The database isn't available right now. Please restart the app.",
    }
    assert not list(tmp_path.iterdir())


def test_save_backup_copy_log_has_no_path(tmp_path, monkeypatch):
    secret_dir = tmp_path / "ZZsecretZZ"
    secret_dir.mkdir()
    destination = secret_dir / "backup.db"
    api, _ = _backup_copy_api(tmp_path, str(destination))
    logged = []
    api._log = logged.append

    assert api.save_backup_copy()["ok"] is True
    monkeypatch.setattr(sab.os, "replace", lambda *args: (_ for _ in ()).throw(PermissionError()))
    assert api.save_backup_copy()["ok"] is False
    assert all("ZZsecretZZ" not in message for message in logged)
    api.close_conn()


def test_save_copy_settings_write_fails_warns(tmp_path, monkeypatch):
    destination = tmp_path / "saved.db"
    api, _ = _backup_copy_api(tmp_path, str(destination))
    logged = []
    api._log = logged.append
    monkeypatch.setattr(prefs, "save_prefs", lambda _: False)

    result = api.save_backup_copy()

    assert result["ok"] is True
    assert result["warning"] == "Your backup was saved, but the app couldn't record where it was saved."
    assert "Manual backup location could not be saved" in logged
    api.close_conn()


def test_save_dialog_opens_in_last_folder(tmp_path, monkeypatch):
    last_folder = tmp_path / "last"
    last_folder.mkdir()
    destination = last_folder / "saved.db"
    api, _ = _backup_copy_api(tmp_path, str(destination))
    window = api._window
    monkeypatch.setattr(prefs, "load_prefs", lambda: {"last_backup_folder": str(last_folder)})

    assert api.save_backup_copy()["ok"] is True
    assert window.kwargs["directory"] == str(last_folder)
    api.close_conn()

    fallback_destination = tmp_path / "fallback.db"
    api, _ = _backup_copy_api(tmp_path, str(fallback_destination))
    window = api._window
    monkeypatch.setattr(prefs, "load_prefs", lambda: {"last_backup_folder": str(tmp_path / "missing")})
    monkeypatch.setattr(sab.os.path, "isdir", lambda path: path == str(tmp_path))

    assert api.save_backup_copy()["ok"] is True
    assert window.kwargs["directory"] == str(tmp_path)
    api.close_conn()


def test_removed_settings_api_gone(tmp_path):
    api, _ = _backup_copy_api(tmp_path, str(tmp_path / "saved.db"))

    assert not hasattr(Api, "choose_backup_folder")
    assert not hasattr(Api, "reset_backup_folder")
    assert not hasattr(Api, "set_backup_keep")
    config_data = api.get_config()
    assert "backup_folder" not in config_data
    assert "backup_folder_is_custom" not in config_data
    assert "backup_keep" not in config_data
    assert "backup_migration_notice" in config_data
    api.close_conn()


# --- _parse_backup_timestamp ---------------------------------------------------

def test_parse_backup_timestamp_valid_filename(tmp_path):
    name = "balancer_20240115_143000.db"
    full_path = str(tmp_path / name)
    assert _parse_backup_timestamp(name, full_path) == "2024-01-15T14:30:00"


def test_parse_backup_timestamp_malformed_name_falls_back_to_mtime(tmp_path):
    f = tmp_path / "not_a_backup.db"
    f.write_text("x")
    # Pin the mtime so the expected value is deterministic.
    stamp = datetime.datetime(2022, 6, 1, 8, 0, 0).timestamp()
    os.utime(f, (stamp, stamp))
    expected = datetime.datetime.fromtimestamp(stamp).isoformat(timespec="seconds")
    assert _parse_backup_timestamp("not_a_backup.db", str(f)) == expected


def test_parse_backup_timestamp_malformed_name_and_missing_file_falls_back_to_min(tmp_path):
    missing = str(tmp_path / "does_not_exist.db")
    result = _parse_backup_timestamp("does_not_exist.db", missing)
    assert result == datetime.datetime.min.isoformat(timespec="seconds")


# --- _list_backup_files / pruning ------------------------------------------------

def _touch(dir_path, name):
    (dir_path / name).write_text("x")


def test_list_backup_files_regular_excludes_prerestore(tmp_path):
    _touch(tmp_path, "balancer_20240101_000000.db")
    _touch(tmp_path, "balancer_20240102_000000.db")
    _touch(tmp_path, "balancer_prerestore_20240103_000000.db")
    _touch(tmp_path, "unrelated.txt")
    files = _list_backup_files(str(tmp_path), prerestore=False)
    assert files == ["balancer_20240101_000000.db", "balancer_20240102_000000.db"]


def test_list_backup_files_prerestore_only(tmp_path):
    _touch(tmp_path, "balancer_20240101_000000.db")
    _touch(tmp_path, "balancer_prerestore_20240102_000000.db")
    _touch(tmp_path, "balancer_prerestore_20240103_000000.db")
    files = _list_backup_files(str(tmp_path), prerestore=True)
    assert files == [
        "balancer_prerestore_20240102_000000.db",
        "balancer_prerestore_20240103_000000.db",
    ]


def test_prune_prerestore_backups_keeps_default_count(tmp_path):
    names = [f"balancer_prerestore_2024010{i}_000000.db" for i in range(1, 6)]  # 5 files
    for n in names:
        _touch(tmp_path, n)
    _prune_prerestore_backups(str(tmp_path))  # default keep=config.PRERESTORE_KEEP
    remaining = _list_backup_files(str(tmp_path), prerestore=True)
    assert len(remaining) == config.PRERESTORE_KEEP
    assert remaining == names[-config.PRERESTORE_KEEP:]


# --- exact-name matching: look-alike files are never listed or pruned ------------

# Files a shared backup folder might hold that share the balancer_*.db shape
# but are not this app's backups.
LOOK_ALIKES = [
    "balancer_old.db",
    "balancer_.db",
    "balancer_main.db",
    "balancer_x_20240101_000000.db",
    "balancer_2024010_000000.db",           # 7-digit date
    "balancer_20240101_0000000.db",         # 7-digit time
    "balancer_20240101000000.db",           # no separator
    "balancer_20240101_000000.db.bak",
    "balancer_20230101_000000.DB",          # dates unused elsewhere: Windows
    "Balancer_20230102_000000.db",          # names are case-insensitive
    "balancer_prerestore_old.db",
    "balancer_prerestore_x_20240101_000000.db",
    "balancer_٢٠٢٤٠١٠١_000000.db",  # non-ASCII digits
    # Script-shaped names the restore list once pasted into an onclick.
    "balancer_');api().export_csv(1);('.db",
    "balancer_20240101_000000');alert(1);('.db",
    "balancer_prerestore_20240101_000000');alert(1);('.db",
]

# Right shape, impossible date or time. All but the last two sort before every
# real backup, so a shape-only check would prune them first.
IMPOSSIBLE_DATES = [
    "balancer_00000000_000000.db",
    "balancer_20230230_000000.db",          # Feb 30
    "balancer_20230001_000000.db",          # month 00
    "balancer_20230100_000000_000001.db",   # day 00
    "balancer_20230229_000000.db",          # Feb 29, not a leap year
    "balancer_20231301_000000.db",          # month 13
    "balancer_20230105_250000.db",          # hour 25
    "balancer_20230106_006000.db",          # minute 60
    "balancer_prerestore_00000000_000000.db",
    "balancer_prerestore_20230230_000000_000001.db",
]
LOOK_ALIKES += IMPOSSIBLE_DATES


def test_backup_filename_re_rejects_trailing_newline():
    assert not sab.BACKUP_FILENAME_RE.match("balancer_20240101_000000.db\n")


def test_is_backup_filename_rejects_impossible_dates():
    for n in IMPOSSIBLE_DATES:
        assert not sab._is_backup_filename(n), n


def test_is_backup_filename_accepts_real_dates():
    for n in ["balancer_20240229_235959.db",            # leap day
              "balancer_20240101_000000_000001.db",
              "balancer_prerestore_19991231_120000.db"]:
        assert sab._is_backup_filename(n), n


def test_restore_refuses_impossible_date_names(tmp_path, monkeypatch):
    # Each bad name is a real, restorable copy, so only the name check can
    # stop it.
    api, backups = _api_with_one_backup(tmp_path, monkeypatch)
    for n in IMPOSSIBLE_DATES:
        shutil.copy2(backups / "balancer_20240101_000000.db", backups / n)
    try:
        for n in IMPOSSIBLE_DATES:
            assert api.restore_backup(n) == {
                "ok": False,
                "error": "That doesn't look like one of this app's backup files.",
            }, n
    finally:
        api.close_conn()
    assert sorted(os.listdir(backups)) == sorted(IMPOSSIBLE_DATES + ["balancer_20240101_000000.db"])


def test_list_backup_files_ignores_look_alikes(tmp_path):
    _touch(tmp_path, "balancer_20240101_000000.db")
    _touch(tmp_path, "balancer_prerestore_20240102_000000.db")
    for n in LOOK_ALIKES:
        _touch(tmp_path, n)
    assert _list_backup_files(str(tmp_path), prerestore=False) == ["balancer_20240101_000000.db"]
    assert _list_backup_files(str(tmp_path), prerestore=True) == ["balancer_prerestore_20240102_000000.db"]


def test_prune_backups_never_deletes_look_alikes(tmp_path):
    # The look-alikes would sort before every real backup, so a loose match
    # would prune them first.
    for n in LOOK_ALIKES:
        _touch(tmp_path, n)
    names = [f"balancer_2024010{i}_000000.db" for i in range(1, 8)]
    for n in names:
        _touch(tmp_path, n)
    _prune_backups(str(tmp_path), datetime.datetime(2024, 2, 1).astimezone())
    _prune_prerestore_backups(str(tmp_path), keep=1)
    left = set(os.listdir(tmp_path))
    assert set(LOOK_ALIKES) <= left
    assert _list_backup_files(str(tmp_path), prerestore=False) == names


def test_list_backups_shows_only_exact_names(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path))
    folder = tmp_path / config.BACKUP_DIRNAME
    folder.mkdir()
    _touch(folder, "balancer_20240101_000000.db")
    _touch(folder, "balancer_prerestore_20240102_000000.db")
    for n in LOOK_ALIKES:
        _touch(folder, n)
    result = Api("test").list_backups()
    assert result["ok"] is True
    assert [b["filename"] for b in result["backups"]] == [
        "balancer_prerestore_20240102_000000.db",
        "balancer_20240101_000000.db",
    ]


# --- _run_automatic_backup --------------------------------------------------------

def test_run_automatic_backup_reports_failure_when_source_missing(tmp_path, monkeypatch):
    # app_dir is redirected to an empty tmp_path, so the source db
    # simply doesn't exist, so the copy itself can't succeed either way.
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path))
    missing_db = str(tmp_path / "does_not_exist.db")
    ok, actual_dir, prune_failed, cleanup_failed = _run_automatic_backup(missing_db)
    assert ok is False
    assert actual_dir == str(tmp_path / config.BACKUP_DIRNAME)
    assert prune_failed == []
    assert cleanup_failed == []


# --- collision-safe names: microseconds, old names still work -------------------

def test_parse_backup_timestamp_name_with_microseconds(tmp_path):
    name = "balancer_20240115_143000_123456.db"
    assert _parse_backup_timestamp(name, str(tmp_path / name)) == "2024-01-15T14:30:00"


def test_list_backup_files_mixes_old_and_new_names_in_time_order(tmp_path):
    names = [
        "balancer_20240101_000000.db",
        "balancer_20240101_000000_000001.db",
        "balancer_20240101_000000_999999.db",
        "balancer_20240101_000001.db",
        "balancer_20240101_000001_500000.db",
    ]
    for n in reversed(names):
        _touch(tmp_path, n)
    assert _list_backup_files(str(tmp_path), prerestore=False) == names


def test_prune_mixed_names_removes_oldest(tmp_path):
    names = [
        "balancer_20240101_000000.db",
        "balancer_20240101_000000_000001.db",
        "balancer_20240102_000000.db",
        "balancer_20240102_000000_000001.db",
    ]
    for n in names:
        _touch(tmp_path, n)
    _prune_backups(str(tmp_path), datetime.datetime(2024, 2, 15).astimezone())
    assert _list_backup_files(str(tmp_path), prerestore=False) == names


class _SteppingNow:
    """Stands in for the datetime module so now() returns the given times in
    order, to force a backup name that is already taken."""

    def __init__(self, times):
        pending = list(times)

        class _DT(datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                return pending.pop(0)

        self.datetime = _DT


def test_make_backup_never_overwrites_a_taken_name(tmp_path, monkeypatch):
    t = datetime.datetime(2024, 1, 1, 9, 0, 0, 0)
    monkeypatch.setattr(sab, "datetime", _SteppingNow([t, t + datetime.timedelta(microseconds=1), t]))
    backups = tmp_path / "backups"
    backups.mkdir()
    taken = backups / "balancer_20240101_090000_000000.db"
    taken.write_text("earlier backup")
    db = tmp_path / "live.db"
    conn = app_db.open_db(str(db))
    conn.close()
    ok, prune_failed, _ = _make_backup(str(db), str(backups))
    assert ok is True and prune_failed == []
    assert taken.read_text() == "earlier backup"
    snapshot = sqlite3.connect(backups / "balancer_20240101_090000_000001.db")
    try:
        assert snapshot.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert snapshot.execute("PRAGMA user_version").fetchone()[0] == config.SCHEMA_VERSION
    finally:
        snapshot.close()


def test_make_backup_rejects_foreign_key_violation_without_pruning_existing(tmp_path):
    live = tmp_path / "live.db"
    conn = app_db.open_db(str(live))
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute(
            "INSERT INTO transactions "
            "(account_id, date, payee, category, notes, amount_cents, cleared, estimated, sort_key, created_at) "
            "VALUES (999, '2024-01-01', 'broken', '', '', 1, 0, 0, 1, '2024-01-01')"
        )
        conn.commit()
    finally:
        conn.close()
    backups = tmp_path / "backups"
    backups.mkdir()
    existing = backups / "balancer_20240101_000000.db"
    existing.write_bytes(b"existing backup")
    before = existing.read_bytes()

    assert _make_backup(str(live), str(backups)) == (False, [], [])
    assert existing.read_bytes() == before
    assert list(backups.iterdir()) == [existing]


def test_new_backups_carry_microseconds(tmp_path):
    db = tmp_path / "live.db"
    conn = app_db.open_db(str(db))
    conn.close()
    backups = tmp_path / "backups"
    ok, _, _ = _make_backup(str(db), str(backups))
    path, _ = _make_prerestore_backup(str(db), str(backups))
    assert ok is True and path is not None
    names = os.listdir(backups)
    assert len(names) == 2
    for n in names:
        m = sab.BACKUP_FILENAME_RE.match(n)
        assert m and m.group(3)


def test_list_backups_breaks_same_second_ties_by_name(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path))
    folder = tmp_path / config.BACKUP_DIRNAME
    folder.mkdir()
    for n in ["balancer_20240101_000000.db", "balancer_20240101_000000_000002.db",
              "balancer_20240101_000000_000001.db"]:
        _touch(folder, n)
    listed = [b["filename"] for b in Api("test").list_backups()["backups"]]
    assert listed == [
        "balancer_20240101_000000_000002.db",
        "balancer_20240101_000000_000001.db",
        "balancer_20240101_000000.db",
    ]


# --- failed prunes are reported, not swallowed ----------------------------------

def _fail_removing(monkeypatch, bad_names):
    real_remove = os.remove

    def remove(path):
        if os.path.basename(path) in bad_names:
            raise PermissionError("locked")
        real_remove(path)

    monkeypatch.setattr(os, "remove", remove)


def test_prune_reports_files_it_could_not_delete(tmp_path, monkeypatch):
    names = [f"balancer_2024010{i}_000000.db" for i in range(1, 6)]
    for n in names:
        _touch(tmp_path, n)
    _fail_removing(monkeypatch, {names[0]})
    assert _prune_backups(str(tmp_path), datetime.datetime(2024, 2, 15).astimezone()) == []
    assert sorted(os.listdir(tmp_path)) == names


def test_prune_prerestore_reports_files_it_could_not_delete(tmp_path, monkeypatch):
    names = [f"balancer_prerestore_2024010{i}_000000.db" for i in range(1, 5)]
    for n in names:
        _touch(tmp_path, n)
    _fail_removing(monkeypatch, {names[0]})
    assert _prune_prerestore_backups(str(tmp_path), keep=2) == [names[0]]


def test_make_backup_passes_prune_failures_up(tmp_path, monkeypatch):
    backups = tmp_path / "backups"
    backups.mkdir()
    old = "balancer_20200101_000000.db"
    _touch(backups, old)
    db = tmp_path / "live.db"
    conn = app_db.open_db(str(db))
    conn.close()
    _fail_removing(monkeypatch, {old})
    assert _make_backup(str(db), str(backups)) == (True, [], [])


def test_run_automatic_backup_passes_prune_failures_up(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path))
    backups = tmp_path / config.BACKUP_DIRNAME
    backups.mkdir()
    old = [f"balancer_2020010{i}_000000.db" for i in range(1, 4)]
    for n in old:
        _touch(backups, n)
    db = tmp_path / "live.db"
    conn = app_db.open_db(str(db))
    conn.close()
    _fail_removing(monkeypatch, {old[0]})
    ok, _, prune_failed, cleanup_failed = _run_automatic_backup(str(db))
    assert ok is True
    assert prune_failed == []
    assert cleanup_failed == []


def test_run_automatic_backup_passes_cleanup_failures_up(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path))
    monkeypatch.setattr(prefs, "load_prefs", lambda: {})
    backups = tmp_path / config.BACKUP_DIRNAME
    backups.mkdir()
    stale = backups / STALE_CANDIDATE
    stale.write_bytes(b"left over")
    db = tmp_path / "live.db"
    conn = app_db.open_db(str(db))
    conn.close()
    _fail_removing(monkeypatch, {stale.name})
    ok, _, prune_failed, cleanup_failed = _run_automatic_backup(str(db))
    assert ok is True
    assert prune_failed == []
    assert cleanup_failed == [f"{stale.name}: PermissionError"]


def test_prune_failed_message_names_the_count():
    assert "2 old backups." in utils._prune_failed_message(2)
    assert "1 old backup." in utils._prune_failed_message(1)


def _api_with_one_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path))
    backups = tmp_path / "backups"
    backups.mkdir()
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path))
    db_path = str(tmp_path / "live.db")
    api = Api("test")
    api.set_conn(app_db.open_db(db_path))
    api.set_db_path(db_path)
    api.create_account("Checking", "100.00", "2024-01-01")
    api._conn.commit()
    shutil.copy2(db_path, backups / "balancer_20240101_000000.db")
    return api, backups


def test_restore_backup_warns_when_prerestore_prune_fails(tmp_path, monkeypatch):
    api, backups = _api_with_one_backup(tmp_path, monkeypatch)
    old_safety = [f"balancer_prerestore_2020010{i}_000000.db" for i in range(1, 5)]
    for n in old_safety:
        _touch(backups, n)
    _fail_removing(monkeypatch, {old_safety[0]})
    result = api.restore_backup("balancer_20240101_000000.db")
    api.close_conn()
    assert result["ok"] is True
    assert "Couldn't delete 1 old backup" in result["warning"]


def test_restore_backup_has_no_warning_when_prune_succeeds(tmp_path, monkeypatch):
    api, _ = _api_with_one_backup(tmp_path, monkeypatch)
    result = api.restore_backup("balancer_20240101_000000.db")
    api.close_conn()
    assert result["ok"] is True
    assert "warning" not in result


def test_backup_notice_messages_join_in_order():
    api = Api("test")
    assert api._backup_notice is None
    api._add_backup_notice("First.")
    api._add_backup_notice("Second.")
    assert api._backup_notice == "First. Second."


# --- candidate validation and publication ---------------------------------------

STALE_CANDIDATE = ".balancer_backup_candidate_0123456789abcdef0123456789abcdef.db"


def _raise_permission_error(*args):
    raise PermissionError("locked")


def _make_real_db(path, marker=0):
    conn = app_db.open_db(str(path))
    conn.execute(f"PRAGMA application_id = {marker}")
    conn.close()


def test_make_backup_rejects_invalid_live_dbs_without_pruning(tmp_path):
    backups = tmp_path / "backups"
    backups.mkdir()
    originals = {}
    for index in range(5):
        name = f"balancer_2024010{index + 1}_000000.db"
        path = backups / name
        _make_real_db(path, index + 1)
        originals[name] = path.read_bytes()
    corrupt = tmp_path / "corrupt.db"
    _make_real_db(corrupt)
    with corrupt.open("r+b") as stream:
        stream.seek(100)
        stream.write(b"not a database")
    non_sqlite = tmp_path / "not-sqlite.db"
    non_sqlite.write_bytes(b"not sqlite")
    for live_db in (corrupt, non_sqlite):
        for _ in range(6):
            assert _make_backup(str(live_db), str(backups)) == (False, [], [])
        assert {name: (backups / name).read_bytes() for name in originals} == originals
        assert sorted(os.listdir(backups)) == sorted(originals)


def test_make_backup_rejects_empty_live_db(tmp_path):
    live_db = tmp_path / "empty.db"
    live_db.touch()
    backups = tmp_path / "backups"
    assert _make_backup(str(live_db), str(backups)) == (False, [], [])
    assert os.listdir(backups) == []


def test_make_backup_accepts_newer_version_and_prunes_valid_backup(tmp_path):
    backups = tmp_path / "backups"
    backups.mkdir()
    for index in range(5):
        _make_real_db(backups / f"balancer_2024010{index + 1}_000000.db", index)
    live_db = tmp_path / "live.db"
    _make_real_db(live_db, 99)
    conn = sqlite3.connect(live_db)
    conn.execute(f"PRAGMA user_version = {config.SCHEMA_VERSION + 1}")
    conn.close()
    assert _make_backup(str(live_db), str(backups)) == (True, [], [])
    retained = _list_backup_files(str(backups), prerestore=False)
    assert len(retained) == 6
    conn = app_db._readonly_connection(str(backups / retained[-1]))
    try:
        assert conn.execute("PRAGMA integrity_check").fetchall()[0][0] == "ok"
    finally:
        conn.close()
    assert not any(sab.BACKUP_CANDIDATE_FILENAME_RE.fullmatch(n) for n in os.listdir(backups))


def test_make_backup_removes_matching_leftover_candidate_only(tmp_path):
    backups = tmp_path / "backups"
    backups.mkdir()
    candidate = backups / ".balancer_backup_candidate_0123456789abcdef0123456789abcdef.db"
    candidate.write_bytes(b"left over")
    look_alike = backups / ".balancer_backup_candidate_not-hex.db"
    look_alike.write_bytes(b"keep")
    journal_look_alike = backups / (candidate.name + "-journal.bak")
    journal_look_alike.write_bytes(b"keep")
    live_db = tmp_path / "live.db"
    _make_real_db(live_db)
    assert _make_backup(str(live_db), str(backups)) == (True, [], [])
    assert not candidate.exists()
    assert look_alike.read_bytes() == b"keep"
    assert journal_look_alike.read_bytes() == b"keep"


def test_make_backup_removes_candidate_when_publication_fails(tmp_path, monkeypatch):
    backups = tmp_path / "backups"
    backups.mkdir()
    original = backups / "balancer_20240101_000000.db"
    _make_real_db(original)
    original_bytes = original.read_bytes()
    live_db = tmp_path / "live.db"
    _make_real_db(live_db)
    monkeypatch.setattr(sab.os, "rename", _raise_permission_error)
    assert _make_backup(str(live_db), str(backups)) == (False, [], [])
    assert original.read_bytes() == original_bytes
    assert _list_backup_files(str(backups), prerestore=False) == [original.name]
    assert not any(sab.BACKUP_CANDIDATE_FILENAME_RE.fullmatch(n) for n in os.listdir(backups))


def test_make_backup_reports_stale_candidate_it_could_not_remove(tmp_path, monkeypatch):
    backups = tmp_path / "backups"
    backups.mkdir()
    stale = backups / STALE_CANDIDATE
    stale.write_bytes(b"left over")
    live_db = tmp_path / "live.db"
    _make_real_db(live_db)
    _fail_removing(monkeypatch, {stale.name})
    assert _make_backup(str(live_db), str(backups)) == (
        True, [], [f"{stale.name}: PermissionError"]
    )
    assert stale.exists()
    assert len(_list_backup_files(str(backups), prerestore=False)) == 1


def test_make_backup_removes_orphaned_candidate_journal(tmp_path):
    backups = tmp_path / "backups"
    backups.mkdir()
    journal = backups / (STALE_CANDIDATE + "-journal")
    journal.write_bytes(b"left over")
    live_db = tmp_path / "live.db"
    _make_real_db(live_db)
    assert _make_backup(str(live_db), str(backups)) == (True, [], [])
    assert not journal.exists()


def test_make_backup_retries_candidate_journal_left_by_failed_cleanup(tmp_path, monkeypatch):
    backups = tmp_path / "backups"
    backups.mkdir()
    stale = backups / STALE_CANDIDATE
    stale.write_bytes(b"left over")
    journal = backups / (STALE_CANDIDATE + "-journal")
    journal.write_bytes(b"left over")
    live_db = tmp_path / "live.db"
    _make_real_db(live_db)
    _fail_removing(monkeypatch, {journal.name})
    assert _make_backup(str(live_db), str(backups)) == (
        True, [], [f"{journal.name}: PermissionError"]
    )
    assert not stale.exists()
    assert journal.exists()
    monkeypatch.undo()
    assert _make_backup(str(live_db), str(backups)) == (True, [], [])
    assert not journal.exists()


def test_log_cleanup_failures_logs_each_file():
    logged = []

    class FakeApi:
        def _log(self, message):
            logged.append(message)

    sab._log_cleanup_failures(FakeApi(), "Exit", ["a.db: PermissionError", "a.db-journal: OSError"])
    sab._log_cleanup_failures(FakeApi(), "Exit", [])
    assert logged == [
        "Exit backup couldn't remove a leftover file: a.db: PermissionError",
        "Exit backup couldn't remove a leftover file: a.db-journal: OSError",
    ]


def _set_old_backup_folder(old_folder):
    assert prefs.save_prefs({"backup_folder": str(old_folder)}) is True


def test_migration_copies_backups(tmp_path):
    old_folder = tmp_path / "old"
    old_folder.mkdir()
    originals = {}
    for index in range(3):
        path = old_folder / f"balancer_2024010{index + 1}_000000.db"
        path.write_bytes(f"backup-{index}".encode())
        originals[path.name] = path.read_bytes()
    (old_folder / "unrelated.txt").write_text("leave me")
    _set_old_backup_folder(old_folder)
    api = Api("test")

    sab.migrate_backup_folder(api)

    destination = tmp_path / config.BACKUP_DIRNAME
    assert {path.name: path.read_bytes() for path in destination.iterdir()} == originals
    assert {path.name: path.read_bytes() for path in old_folder.glob("*.db")} == originals
    assert (old_folder / "unrelated.txt").exists()
    assert api._backup_migration_notice == {"kind": "copied", "count": 3, "folder": str(old_folder)}
    assert "backup_folder" not in prefs.load_prefs()


def test_migration_reports_one_backup(tmp_path):
    old_folder = tmp_path / "old"
    old_folder.mkdir()
    (old_folder / "balancer_20240101_000000.db").write_bytes(b"backup")
    _set_old_backup_folder(old_folder)
    api = Api("test")

    sab.migrate_backup_folder(api)

    assert api._backup_migration_notice == {"kind": "copied", "count": 1, "folder": str(old_folder)}


def test_migration_skips_existing_names(tmp_path):
    old_folder = tmp_path / "old"
    old_folder.mkdir()
    name = "balancer_20240101_000000.db"
    (old_folder / name).write_bytes(b"old")
    destination = tmp_path / config.BACKUP_DIRNAME
    destination.mkdir()
    (destination / name).write_bytes(b"existing")
    _set_old_backup_folder(old_folder)

    sab.migrate_backup_folder(Api("test"))

    assert (destination / name).read_bytes() == b"existing"
    assert (old_folder / name).read_bytes() == b"old"


def test_migration_copy_failure_keeps_setting(tmp_path, monkeypatch):
    old_folder = tmp_path / "old"
    old_folder.mkdir()
    for index in range(2):
        (old_folder / f"balancer_2024010{index + 1}_000000.db").write_bytes(b"backup")
    _set_old_backup_folder(old_folder)
    api = Api("test")
    logged = []
    api._log = logged.append
    real_copyfile = sab.shutil.copyfile
    calls = []

    def fail_second_copy(source, destination):
        calls.append(source)
        if len(calls) == 2:
            raise OSError("copy failed")
        return real_copyfile(source, destination)

    monkeypatch.setattr(sab.shutil, "copyfile", fail_second_copy)
    sab.migrate_backup_folder(api)

    destination = tmp_path / config.BACKUP_DIRNAME
    assert prefs.load_prefs()["backup_folder"] == str(old_folder)
    assert not list(destination.glob("*.tmp"))
    assert "Couldn't copy your backups" in api._backup_notice
    assert any(message.startswith("Backup-folder migration failed:") for message in logged)
    assert api._backup_migration_notice is None


def test_migration_missing_folder(tmp_path):
    old_folder = tmp_path / "missing"
    _set_old_backup_folder(old_folder)
    api = Api("test")

    sab.migrate_backup_folder(api)

    assert "backup_folder" not in prefs.load_prefs()
    assert api._backup_migration_notice == {"kind": "missing", "count": 0, "folder": str(old_folder)}


def test_migration_empty_folder(tmp_path):
    old_folder = tmp_path / "old"
    old_folder.mkdir()
    (old_folder / "unrelated.txt").write_text("not a backup")
    _set_old_backup_folder(old_folder)
    api = Api("test")

    sab.migrate_backup_folder(api)

    assert "backup_folder" not in prefs.load_prefs()
    assert api._backup_migration_notice == {"kind": "empty", "count": 0, "folder": str(old_folder)}


def test_migration_same_as_app_folder(tmp_path):
    _set_old_backup_folder(tmp_path / config.BACKUP_DIRNAME)
    api = Api("test")

    sab.migrate_backup_folder(api)

    assert "backup_folder" not in prefs.load_prefs()
    assert api._backup_migration_notice is None


def test_migration_settings_write_fails(tmp_path, monkeypatch):
    old_folder = tmp_path / "old"
    old_folder.mkdir()
    (old_folder / "balancer_20240101_000000.db").write_bytes(b"backup")
    _set_old_backup_folder(old_folder)
    api = Api("test")
    logged = []
    api._log = logged.append
    real_save_prefs = prefs.save_prefs
    monkeypatch.setattr(prefs, "save_prefs", lambda _: False)

    sab.migrate_backup_folder(api)

    destination = tmp_path / config.BACKUP_DIRNAME
    assert (destination / "balancer_20240101_000000.db").exists()
    assert prefs.load_prefs()["backup_folder"] == str(old_folder)
    assert "Couldn't save the backup-folder migration setting" in api._backup_notice
    assert "Could not remove old backup folder setting" in logged
    assert api._backup_migration_notice is None

    monkeypatch.setattr(prefs, "save_prefs", real_save_prefs)
    sab.migrate_backup_folder(api)

    assert len(list(destination.iterdir())) == 1
    assert "backup_folder" not in prefs.load_prefs()


def _retention_name(when, sequence=0):
    return f"balancer_{when:%Y%m%d}_{when:%H%M%S}_{sequence:06d}.db"


def test_retention_keeps_last_week():
    now = datetime.datetime(2026, 5, 20, 12, tzinfo=datetime.timezone.utc)
    backups = [(_retention_name(now - datetime.timedelta(days=day), item),
                (now - datetime.timedelta(days=day, hours=item)).isoformat())
               for day in range(10) for item in range(3)]
    kept = sab.select_kept(backups, now)
    assert all(name in kept for name, _ in backups if int(name[9:17]) >= 20260514)


def test_retention_one_per_day_to_30_days():
    now = datetime.datetime(2026, 5, 20, 12, tzinfo=datetime.timezone.utc)
    backups = [(_retention_name(now - datetime.timedelta(days=day, hours=item), item),
                (now - datetime.timedelta(days=day, hours=item)).isoformat())
               for day in range(7, 41) for item in range(3)]
    kept = sab.select_kept(backups, now)
    for day in range(7, 30):
        names = [name for name, created in backups if (now.date() - datetime.datetime.fromisoformat(created).date()).days == day]
        assert names[0] in kept


def test_retention_always_keeps_ten_newest():
    now = datetime.datetime(2026, 5, 20, 12, tzinfo=datetime.timezone.utc)
    backups = [(_retention_name(now - datetime.timedelta(days=61 + day)),
                (now - datetime.timedelta(days=61 + day)).isoformat()) for day in range(15)]
    assert sab.select_kept(backups, now) == {name for name, _ in backups[:10]}


def test_retention_same_second_keeps_newest_by_name(tmp_path):
    """Backups made in the same second differ only in the microsecond part
    of their names; the newest by name are the ones kept."""
    when = datetime.datetime(2026, 1, 1, 9, 30, 15)
    names = [_retention_name(when, sequence) for sequence in range(12)]
    for name in names:
        _touch(tmp_path, name)
    assert _prune_backups(str(tmp_path), datetime.datetime(2026, 5, 20).astimezone()) == []
    assert _list_backup_files(str(tmp_path), prerestore=False) == names[2:]


def test_retention_caps_at_100():
    now = datetime.datetime(2026, 5, 20, 12, tzinfo=datetime.timezone.utc)
    recent = [(_retention_name(now - datetime.timedelta(days=index % 7, minutes=index), index),
               (now - datetime.timedelta(days=index % 7, minutes=index)).isoformat()) for index in range(150)]
    daily = [(_retention_name(now - datetime.timedelta(days=day), day),
              (now - datetime.timedelta(days=day)).isoformat()) for day in range(7, 30)]
    kept = sab.select_kept(recent + daily, now)
    assert len(kept) == 100
    assert all(name in kept for name, _ in daily)


def test_retention_ignores_prerestore(tmp_path):
    names = [f"balancer_prerestore_2020010{day}_000000.db" for day in range(1, 5)]
    for name in names:
        _touch(tmp_path, name)
    assert _prune_backups(str(tmp_path), datetime.datetime(2026, 5, 20).astimezone()) == []
    _prune_prerestore_backups(str(tmp_path))
    assert _list_backup_files(str(tmp_path), prerestore=True) == names[-config.PRERESTORE_KEEP:]


def test_backups_summary(tmp_path):
    destination = tmp_path / "saved.db"
    api, _ = _backup_copy_api(tmp_path, str(destination))
    assert api.save_backup_copy()["ok"] is True
    backups = tmp_path / config.BACKUP_DIRNAME
    backups.mkdir()
    _touch(backups, "balancer_20240101_000000.db")
    _touch(backups, "balancer_20240102_000000.db")
    saved = prefs.load_prefs()
    assert saved["last_manual_backup"]["path"] == str(destination)
    assert saved["last_backup_folder"] == str(tmp_path)
    summary = api.get_backups_summary()
    assert summary["last_backup"] == "2024-01-02T00:00:00"
    assert summary["kept"] == 2
    assert summary["oldest"] == "2024-01-01T00:00:00"
    assert summary["last_saved"]["exists"] is True
    destination.unlink()
    assert api.get_backups_summary()["last_saved"]["exists"] is False
    api.close_conn()
