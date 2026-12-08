"""ui_drive fixture for the export-min-window scenario.

Creates one account and saves the app's logical minimum window size, scaled
for the system DPI and placed inside the primary work area. Writes only inside
UI_DRIVE_APP_DIR.
"""
import ctypes
import datetime
import json
import os
import sys
import time
from ctypes import wintypes

app_dir = os.environ["UI_DRIVE_APP_DIR"]
sys.path.insert(0, app_dir)

from app.api import Api  # noqa: E402
from app import config, db  # noqa: E402

MIN_SIZE_LOGICAL = (680, 650)
MONITOR_DEFAULTTOPRIMARY = 1


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


user32 = ctypes.WinDLL("user32", use_last_error=True)
try:
    user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
except Exception:
    pass
user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
user32.MonitorFromPoint.restype = wintypes.HMONITOR
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]


def primary_work_area():
    monitor = user32.MonitorFromPoint(wintypes.POINT(0, 0), MONITOR_DEFAULTTOPRIMARY)
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        raise OSError("GetMonitorInfoW failed")
    return info.rcWork


def build():
    """Create an account and a minimum-size saved window preference."""
    db_path = os.path.join(app_dir, config.DB_FILENAME)
    conn = db.open_db(db_path)
    api = Api("ui-check")
    api.set_conn(conn)
    api.set_db_path(db_path)
    account = api.create_account("Checking", "100.00", datetime.date.today().isoformat())["account"]
    conn.commit()

    scale = user32.GetDpiForSystem() / 96
    width = round(MIN_SIZE_LOGICAL[0] * scale)
    height = round(MIN_SIZE_LOGICAL[1] * scale)
    work = primary_work_area()
    window = {"x": work.left + 20, "y": work.top + 20, "width": width, "height": height}
    pref_path = os.path.join(app_dir, "simple_account_balancer.pref")
    with open(pref_path, "w", encoding="utf-8") as pref_file:
        json.dump({"window": window, "active_account_id": account["id"]}, pref_file)
    return conn, {"account_id": account["id"], "window": window, "scale": scale}


if __name__ == "__main__":
    conn, facts = build()
    conn.close()
    print(json.dumps(facts), flush=True)
    while True:
        time.sleep(60)
