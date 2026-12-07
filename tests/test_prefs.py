"""The settings file is written safely and a damaged one is kept aside."""

import json
import os

import pytest

from app import paths, prefs

FOLDER_MARKER = "PrefsFolderMarker"
PREF_NAME = "simple_account_balancer.pref"


@pytest.fixture
def app_folder(tmp_path, monkeypatch):
    folder = tmp_path / FOLDER_MARKER
    folder.mkdir()
    monkeypatch.setattr(paths, "app_dir", lambda: str(folder))
    return folder


@pytest.fixture
def logged(monkeypatch):
    lines = []
    monkeypatch.setattr(prefs, "_log_sink", lines.append)
    return lines


def pref_file(folder):
    return folder / PREF_NAME


def leftovers(folder):
    return [p.name for p in folder.iterdir() if p.name.endswith(".tmp")]


def test_save_then_load_round_trips(app_folder, logged):
    data = {"theme": "light", "window": {"x": 1, "y": 2, "width": 3, "height": 4}}
    assert prefs.save_prefs(data) is True
    assert prefs.load_prefs() == data
    assert leftovers(app_folder) == []
    assert logged == []


def test_missing_file_is_first_run_and_logs_nothing(app_folder, logged):
    assert prefs.load_prefs() == {}
    assert logged == []


def test_failed_write_leaves_existing_settings_unchanged(app_folder, logged, monkeypatch):
    original = {"theme": "light"}
    pref_file(app_folder).write_text(json.dumps(original), encoding="utf-8")

    def broken_dump(obj, f):
        f.write('{"theme": "da')   # partial write, then the crash
        raise OSError(28, "No space left on device", str(app_folder))

    monkeypatch.setattr(prefs.json, "dump", broken_dump)
    assert prefs.save_prefs({"theme": "dark"}) is False
    monkeypatch.setattr(prefs.json, "dump", json.dump)

    assert prefs.load_prefs() == original
    assert leftovers(app_folder) == []
    assert logged == ["Could not save settings: OSError: No space left on device"]


def test_failed_swap_leaves_existing_settings_unchanged(app_folder, logged, monkeypatch):
    original = {"theme": "light"}
    pref_file(app_folder).write_text(json.dumps(original), encoding="utf-8")

    def refuse(src, dst):
        raise PermissionError(13, "Access is denied", str(dst))

    monkeypatch.setattr(prefs.os, "replace", refuse)
    assert prefs.save_prefs({"theme": "dark"}) is False
    monkeypatch.setattr(prefs.os, "replace", os.replace)

    assert json.loads(pref_file(app_folder).read_text(encoding="utf-8")) == original
    assert leftovers(app_folder) == []
    assert logged == ["Could not save settings: PermissionError: Access is denied"]


@pytest.mark.parametrize("content", ['{"theme": "da', "[1, 2]", "\xff\xfe junk"])
def test_damaged_file_is_kept_aside_and_logged(app_folder, logged, content):
    path = pref_file(app_folder)
    path.write_bytes(content.encode("latin-1"))

    assert prefs.load_prefs() == {}

    assert not path.exists()
    kept = [p for p in app_folder.iterdir() if p.name.startswith(PREF_NAME + ".corrupt-")]
    assert len(kept) == 1
    assert kept[0].read_bytes() == content.encode("latin-1")
    assert len(logged) == 1
    assert logged[0].startswith("Settings file unreadable, kept aside: ")
    assert FOLDER_MARKER not in logged[0]


def test_next_save_after_damage_starts_fresh_without_touching_kept_copy(app_folder, logged):
    pref_file(app_folder).write_text("not json", encoding="utf-8")
    data = prefs.load_prefs()
    data["theme"] = "dark"
    assert prefs.save_prefs(data) is True

    assert prefs.load_prefs() == {"theme": "dark"}
    kept = [p for p in app_folder.iterdir() if ".corrupt-" in p.name]
    assert len(kept) == 1
    assert kept[0].read_text(encoding="utf-8") == "not json"


def test_unopenable_file_is_left_in_place(app_folder, logged, monkeypatch):
    path = pref_file(app_folder)
    path.write_text('{"theme": "light"}', encoding="utf-8")
    real_open = open

    def locked_open(file, mode="r", *args, **kwargs):
        if os.fspath(file) == str(path):
            raise PermissionError(13, "Access is denied", str(file))
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr("builtins.open", locked_open)
    assert prefs.load_prefs() == {}
    monkeypatch.setattr("builtins.open", real_open)

    assert path.exists()
    assert [p.name for p in app_folder.iterdir()] == [path.name]
    assert logged == ["Settings file not read: PermissionError: Access is denied"]


def test_failing_logger_does_not_break_a_save(app_folder, monkeypatch):
    def broken_log(msg):
        raise RuntimeError("log down")

    monkeypatch.setattr(prefs, "_log_sink", broken_log)
    monkeypatch.setattr(prefs.os, "replace", lambda src, dst: (_ for _ in ()).throw(OSError(13, "x")))
    assert prefs.save_prefs({"theme": "dark"}) is False


def test_api_routes_prefs_lines_to_its_debug_log(app_folder, monkeypatch):
    from app.api import Api

    monkeypatch.setattr(prefs, "_log_sink", None)
    api = Api("test")
    assert prefs._log_sink.__self__ is api
    assert prefs._log_sink.__func__ is Api._log
