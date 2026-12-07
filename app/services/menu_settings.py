"""Menu settings helpers for themes, startup checks, help, and safe exit."""
import os
import re
import threading
import urllib.parse

from app.paths import app_dir
from app.prefs import load_prefs, save_prefs
from app.utils import describe_error


_THEME_NAME = re.compile(r"[a-z][a-z0-9-]{0,31}")
THEMES = ("dark", "light")
DEFAULT_ABOUT_LINKS = (
    ("Website", "https://jde-projects.com"),
    ("GitHub", "https://github.com/JDE-Projects/Simple-Account-Balancer"),
    ("Buy me a coffee", "https://ko-fi.com/jdeprojects"),
)


def set_allowed_themes(themes) -> tuple:
    """Validate and store the themes the app makes available."""
    global THEMES
    if isinstance(themes, str):
        raise ValueError("Themes must be an iterable of theme names.")
    try:
        supplied = tuple(themes)
    except TypeError as error:
        raise ValueError("Themes must be an iterable of theme names.") from error
    if any(not isinstance(theme, str) or _THEME_NAME.fullmatch(theme) is None for theme in supplied):
        raise ValueError("Each theme name must use lowercase letters, numbers, or hyphens.")
    THEMES = tuple(dict.fromkeys(("dark", *supplied)))
    return THEMES


def allowed_themes() -> tuple:
    return THEMES


def _load_theme() -> str:
    theme = load_prefs().get("theme")
    return theme if theme in allowed_themes() else "dark"


def get_theme():
    return _load_theme()


def save_theme(log, theme):
    if not isinstance(theme, str) or theme not in allowed_themes():
        return {"ok": False}
    prefs = load_prefs()
    prefs["theme"] = theme
    if save_prefs(prefs):
        log(f"Theme set to {theme}")
        return {"ok": True}
    log("Could not save theme pref")
    return {"ok": False}


def _load_startup_check() -> bool:
    on = load_prefs().get("startup_update_check")
    return on if type(on) is bool else True


def save_startup_check(log, on):
    if type(on) is not bool:
        return {"ok": False, "error": "Startup update check must be on or off."}
    prefs = load_prefs()
    prefs["startup_update_check"] = on
    if not save_prefs(prefs):
        log("Could not save startup update check setting")
        return {"ok": False, "error": "Couldn't save the setting."}
    log(f"Startup update check set to {'on' if on else 'off'}")
    return {"ok": True, "on": on}


def open_readme(log):
    """Open the shipped README with the Windows default app."""
    path = os.path.join(app_dir(), "README.txt")
    if not os.path.isfile(path):
        log("View README: README.txt not found in the app folder")
        return {"ok": False, "error": "The README file isn't in the app folder."}
    try:
        os.startfile(path)
    except OSError as error:
        log(f"View README failed ({describe_error(error)})")
        return {"ok": False, "error": "Couldn't open the README file."}
    log("View README opened")
    return {"ok": True}


def about_links(links, log):
    """Return only labelled HTTPS links for the About window, logging skips."""
    result = []
    for entry in links or ():
        try:
            label, url = entry
        except (TypeError, ValueError):
            log("About link skipped: not a label and address pair")
            continue
        try:
            parts = urllib.parse.urlsplit(url) if isinstance(url, str) else None
        except ValueError:
            parts = None
        if not isinstance(label, str) or not label.strip() or parts is None or parts.scheme != "https" or not parts.netloc:
            log("About link skipped: needs a label and an https address")
            continue
        result.append({"label": label, "url": url})
    return result


def request_close(window, log, failure_log="close_app failed"):
    """Close through pywebview after a bridge reply has returned to the page."""
    if window is None:
        log(f"{failure_log}: no application window")
        return {"ok": False, "error": "The application window is not available."}
    caller = threading.current_thread()
    if caller is threading.main_thread():
        return _destroy(window, log, failure_log)

    def destroy_after_caller():
        caller.join()
        _destroy(window, log, failure_log)

    threading.Thread(target=destroy_after_caller, name="close-after-reply", daemon=True).start()
    return {"ok": True}


def _destroy(window, log, failure_log):
    try:
        window.destroy()
    except Exception as error:
        log(f"{failure_log} ({describe_error(error)})")
        return {"ok": False, "error": "Couldn't close the application."}
    return {"ok": True}
