"""Tests for the menu settings service and its bridge/config wiring."""

import pytest

from app import db
from app.api import Api
import app.services.menu_settings as app


@pytest.fixture(autouse=True)
def reset_settings(monkeypatch, tmp_path):
    prefs = {}
    monkeypatch.setattr(app, "THEMES", ("dark", "light"))
    monkeypatch.setattr(app, "app_dir", lambda: str(tmp_path))
    monkeypatch.setattr(app, "describe_error", lambda error: type(error).__name__)
    monkeypatch.setattr(app, "load_prefs", lambda: dict(prefs))
    monkeypatch.setattr(app, "save_prefs", lambda updated: prefs.update(updated) is None)
    return prefs


# 1. Theme save accepts an allowed theme and stores it.
def test_theme_save_accepts_allowed_theme_and_stores_it(reset_settings):
    assert app.save_theme(lambda _: None, "light") == {"ok": True}
    assert reset_settings["theme"] == "light"


# 2. Theme save refuses an unknown or non-text theme.
@pytest.mark.parametrize("theme", ("ocean", None, 5))
def test_theme_save_refuses_unknown_or_non_text_theme(reset_settings, theme):
    assert app.save_theme(lambda _: None, theme) == {"ok": False}
    assert reset_settings == {}


# 3. A stored theme no longer allowed loads as dark.
def test_stored_theme_no_longer_allowed_loads_as_dark(monkeypatch):
    monkeypatch.setattr(app, "load_prefs", lambda: {"theme": "ocean"})
    assert app.get_theme() == "dark"


# 4. A failed prefs save returns ok false and logs.
def test_theme_failed_prefs_save_returns_false_and_logs(monkeypatch):
    logged = []
    monkeypatch.setattr(app, "save_prefs", lambda _: False)
    assert app.save_theme(logged.append, "light") == {"ok": False}
    assert logged == ["Could not save theme pref"]


# 5. Extra themes are added, dark always kept, bad names refused.
def test_extra_themes_keep_dark_and_bad_names_are_refused():
    assert app.set_allowed_themes(("light", "ocean", "ocean")) == ("dark", "light", "ocean")
    with pytest.raises(ValueError):
        app.set_allowed_themes(("bad theme",))


# 6. Startup check defaults to on, saves on/off, and refuses non-booleans.
@pytest.mark.parametrize("value", (0, "false", None))
def test_startup_check_defaults_on_and_refuses_non_booleans(monkeypatch, value):
    monkeypatch.setattr(app, "load_prefs", lambda: {"startup_update_check": value})
    assert app._load_startup_check() is True
    assert app.save_startup_check(lambda _: None, 1)["ok"] is False


def test_startup_check_saves_on_and_off(reset_settings):
    assert app.save_startup_check(lambda _: None, False) == {"ok": True, "on": False}
    assert app._load_startup_check() is False
    assert app.save_startup_check(lambda _: None, True) == {"ok": True, "on": True}


# 7. Startup check failed save returns the error and logs.
def test_startup_check_failed_save_returns_error_and_logs(monkeypatch):
    logged = []
    monkeypatch.setattr(app, "save_prefs", lambda _: False)
    assert app.save_startup_check(logged.append, False) == {"ok": False, "error": "Couldn't save the setting."}
    assert logged == ["Could not save startup update check setting"]


# 8. open_readme with no README returns the plain error and logs.
def test_open_readme_missing_file_returns_plain_error_and_logs(monkeypatch):
    logged = []
    monkeypatch.setattr(app.os, "startfile", lambda _: pytest.fail("README must not be opened"), raising=False)
    assert app.open_readme(logged.append) == {"ok": False, "error": "The README file isn't in the app folder."}
    assert logged == ["View README: README.txt not found in the app folder"]


# 9. open_readme when opening fails returns the plain error and logs.
def test_open_readme_open_failure_returns_plain_error_and_logs(monkeypatch, tmp_path):
    (tmp_path / "README.txt").write_text("README", encoding="utf-8")
    logged = []

    def fail(_):
        raise OSError("blocked")

    monkeypatch.setattr(app.os, "startfile", fail, raising=False)
    assert app.open_readme(logged.append) == {"ok": False, "error": "Couldn't open the README file."}
    assert logged == ["View README failed (OSError)"]


# 10. About links keep valid HTTPS pairs and log every malformed or non-HTTPS entry.
def test_about_links_keep_https_pairs_and_log_every_skip():
    logged = []
    result = app.about_links((("Plain", "http://example.invalid"), ("", "https://example.invalid/blank"), ("No host", "https:///path"), ("Not a pair",), ("Malformed", "https://["), ("Good", "https://example.invalid/good")), logged.append)
    assert result == [{"label": "Good", "url": "https://example.invalid/good"}]
    assert len(logged) == 5
    assert all(message.startswith("About link skipped") for message in logged)


def test_default_about_links_use_expected_addresses():
    assert app.DEFAULT_ABOUT_LINKS == (("Website", "https://jde-projects.com"), ("GitHub", "https://github.com/JDE-Projects/Simple-Account-Balancer"), ("Buy me a coffee", "https://ko-fi.com/jdeprojects"))


def test_request_close_reports_missing_window_and_destroy_failure():
    logged = []
    assert app.request_close(None, logged.append) == {"ok": False, "error": "The application window is not available."}
    assert logged == ["close_app failed: no application window"]

    class BrokenWindow:
        def destroy(self):
            raise RuntimeError("blocked")

    assert app.request_close(BrokenWindow(), logged.append) == {"ok": False, "error": "Couldn't close the application."}
    assert logged[-1] == "close_app failed (RuntimeError)"


def _api_with_account(tmp_path):
    api = Api("test")
    db_path = tmp_path / "live.db"
    api.set_conn(db.open_db(str(db_path)))
    api.set_db_path(str(db_path))
    api._conn.execute(
        "INSERT INTO accounts (name, starting_balance_cents, starting_date, created_at) "
        "VALUES ('Checking', 0, '2024-01-01', '2024-01-01')"
    )
    api._conn.commit()
    return api


def test_get_config_menu_keys(tmp_path):
    api = _api_with_account(tmp_path)

    config = api.get_config()

    assert config["themes"] == ["dark", "light"]
    assert config["startup_update_check"] is True
    assert config["debug_on"] is False
    assert config["update_link"] == "https://github.com/JDE-Projects/Simple-Account-Balancer/blob/main/README.md#updating"
    assert len(config["about_links"]) == 3


def test_get_config_startup_check_off(tmp_path):
    api = _api_with_account(tmp_path)
    assert api.save_startup_check(False) == {"ok": True, "on": False}

    assert api.get_config()["startup_update_check"] is False


def test_api_menu_bridge_methods_report_missing_window_readme_and_invalid_startup_check(tmp_path, monkeypatch):
    api = Api("test")
    monkeypatch.setattr(app, "app_dir", lambda: str(tmp_path))

    assert api.close_app() == {"ok": False, "error": "The application window is not available."}
    assert api.open_readme() == {"ok": False, "error": "The README file isn't in the app folder."}
    assert api.save_startup_check("yes")["ok"] is False
