"""Local application preferences."""

import json
import os
import tempfile
import time

from app import paths
from app.utils import describe_error


# ---------------------------------------------------------------------------
# Preferences: a small local file next to the app, not stored in the db.
# Module-level so startup can read it before any Api/window exists (needed for
# the one-time copy of backups from an old custom backup folder).
#
# One JSON file holds every persisted setting. Always read-merge-write through
# load_prefs / save_prefs, never overwrite the file with a single key. Writes
# go to a temporary file swapped in with os.replace, so a crash mid-write
# keeps the previous settings, and save_prefs returns True only on success.
# A file that opens but will not parse is kept aside, not wiped; one that
# cannot be opened (locked, no access) is left in place. Log lines carry
# describe_error(e) only, never a path or the error's own message.
# ---------------------------------------------------------------------------
_log_sink = None


def set_log(log) -> None:
    """Route prefs log lines to the debug log. The Api sets this when it is
    created; before that, lines are dropped."""
    global _log_sink
    _log_sink = log


def _log_quietly(msg: str) -> None:
    if _log_sink is None:
        return
    try:
        _log_sink(msg)
    except Exception:
        pass


def _pref_path() -> str:
    return os.path.join(paths.app_dir(), "simple_account_balancer.pref")


def load_prefs() -> dict:
    """Full prefs dict. Missing file: first run. Damaged file: kept aside, logged."""
    path = _pref_path()
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return {}
    except OSError as e:
        # Couldn't be read (locked, no access): not damaged, so left in place.
        _log_quietly(f"Settings file not read: {describe_error(e)}")
        return {}
    try:
        data = json.loads(raw.decode("utf-8"))
        if isinstance(data, dict):
            return data
        raise ValueError("prefs root is not an object")
    except Exception as e:
        reason = describe_error(e)
        try:
            aside = f"{path}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}"
            os.replace(path, aside)
            _log_quietly(f"Settings file unreadable, kept aside: {reason}")
        except Exception as move_error:
            _log_quietly(f"Settings file unreadable ({reason}), not kept "
                         f"aside: {describe_error(move_error)}")
        return {}


def save_prefs(prefs: dict) -> bool:
    """Write safely. A False result must surface a visible error, not silence."""
    path = _pref_path()
    try:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".",
                                   prefix=".pref_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(prefs, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            return True
        except Exception:
            try:
                os.remove(tmp)
            except OSError as e:
                _log_quietly("Temporary settings file not removed: "
                             f"{describe_error(e)}")
            raise
    except Exception as e:
        _log_quietly(f"Could not save settings: {describe_error(e)}")
        return False
