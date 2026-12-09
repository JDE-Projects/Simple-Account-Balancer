"""Tests for how the Api handles a failed .pref write (save_prefs returning
False): user-facing settings must surface a real error, while account
operations whose db change already succeeded must not be failed just because
the pref write failed. All db access happens against a fresh sqlite file
inside tmp_path; save_prefs itself is monkeypatched so no real .pref file
needs to be involved."""
from app import db, paths, prefs
from app.api import Api


class _FakeWindow:
    """Stands in for the pywebview window; only create_file_dialog is used."""

    def __init__(self, folder):
        self._folder = folder

    def create_file_dialog(self, *_args, **_kwargs):
        return (self._folder,)


def _make_api(tmp_path, monkeypatch):
    # Redirect app_dir so any accidental real pref read/write during a test
    # stays inside tmp_path rather than touching the repo's own .pref file.
    monkeypatch.setattr(paths, "app_dir", lambda: str(tmp_path))
    conn = db.open_db(str(tmp_path / "test.db"))
    api = Api("test")
    api.set_conn(conn)
    api.set_db_path(str(tmp_path / "test.db"))
    return api


# --- Fix 2a: user-facing settings must report the failure -------------------

def test_choose_backup_folder_reports_error_when_pref_write_fails(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    api.set_window(_FakeWindow(str(tmp_path)))
    monkeypatch.setattr(prefs, "save_prefs", lambda prefs: False)
    result = api.choose_backup_folder()
    assert result["ok"] is False
    assert "error" in result


def test_choose_backup_folder_succeeds_when_pref_write_succeeds(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    api.set_window(_FakeWindow(str(tmp_path)))
    monkeypatch.setattr(prefs, "save_prefs", lambda prefs: True)
    result = api.choose_backup_folder()
    assert result["ok"] is True
    assert result["backup_folder"] == str(tmp_path)


def test_reset_backup_folder_reports_error_when_pref_write_fails(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    monkeypatch.setattr(prefs, "save_prefs", lambda prefs: False)
    result = api.reset_backup_folder()
    assert result["ok"] is False
    assert "error" in result


def test_reset_backup_folder_succeeds_when_pref_write_succeeds(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    monkeypatch.setattr(prefs, "save_prefs", lambda prefs: True)
    result = api.reset_backup_folder()
    assert result["ok"] is True
    assert result["backup_folder_is_custom"] is False


def test_set_backup_keep_reports_error_when_pref_write_fails(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    monkeypatch.setattr(prefs, "save_prefs", lambda prefs: False)
    result = api.set_backup_keep(10)
    assert result["ok"] is False
    assert "error" in result


def test_set_backup_keep_succeeds_when_pref_write_succeeds(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    monkeypatch.setattr(prefs, "save_prefs", lambda prefs: True)
    result = api.set_backup_keep(10)
    assert result["ok"] is True
    assert result["backup_keep"] == 10


# --- Fix 2b: account ops must succeed even when the pref write fails --------

def test_create_account_succeeds_even_if_pref_write_fails(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    monkeypatch.setattr(prefs, "save_prefs", lambda prefs: False)
    result = api.create_account("Checking", "100.00", "2024-01-01")
    assert result["ok"] is True
    assert result["warning"] == "Account created, but the settings file couldn't be saved."
    count = api._conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    assert count == 1


def test_create_second_account_warns_it_was_not_switched_to(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    first = api.create_account("Checking", "100.00", "2024-01-01")
    first_id = first["account"]["id"]

    monkeypatch.setattr(prefs, "save_prefs", lambda prefs: False)
    result = api.create_account("Savings", "50.00", "2024-01-01")
    assert result["ok"] is True
    assert result["account"]["id"] == first_id
    assert result["warning"] == "Account created, but couldn't switch to it. Pick it from the account list."


def test_create_account_has_no_warning_when_pref_write_succeeds(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    result = api.create_account("Checking", "100.00", "2024-01-01")
    assert result["ok"] is True
    assert "warning" not in result


def test_set_active_account_reports_error_when_pref_write_fails(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    # Real save_prefs (redirected to tmp_path via app_dir) so the setup
    # accounts actually land in the .pref file before the failure is forced.
    first = api.create_account("Checking", "100.00", "2024-01-01")
    first_id = next(a["id"] for a in first["accounts"] if a["name"] == "Checking")
    second = api.create_account("Savings", "50.00", "2024-01-01")
    second_id = next(a["id"] for a in second["accounts"] if a["name"] == "Savings")
    api.set_active_account(first_id)

    monkeypatch.setattr(prefs, "save_prefs", lambda prefs: False)
    result = api.set_active_account(second_id)
    assert result == {"ok": False, "error": "Couldn't save the account choice."}
    assert api.get_config()["account"]["id"] == first_id


def test_delete_account_succeeds_even_if_pref_write_fails(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    # Real save_prefs (redirected to tmp_path via app_dir) so the setup
    # accounts actually land in the .pref file before the failure is forced.
    api.create_account("Checking", "100.00", "2024-01-01")
    second = api.create_account("Savings", "50.00", "2024-01-01")
    second_id = next(a["id"] for a in second["accounts"] if a["name"] == "Savings")

    monkeypatch.setattr(prefs, "save_prefs", lambda prefs: False)
    result = api.delete_account(second_id)
    assert result["ok"] is True
    assert result["warning"] == "Account deleted, but the settings file couldn't be saved."
    remaining = api._conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    assert remaining == 1


def test_delete_account_has_no_warning_when_pref_write_succeeds(tmp_path, monkeypatch):
    api = _make_api(tmp_path, monkeypatch)
    api.create_account("Checking", "100.00", "2024-01-01")
    second = api.create_account("Savings", "50.00", "2024-01-01")
    second_id = next(a["id"] for a in second["accounts"] if a["name"] == "Savings")

    result = api.delete_account(second_id)
    assert result["ok"] is True
    assert "warning" not in result
