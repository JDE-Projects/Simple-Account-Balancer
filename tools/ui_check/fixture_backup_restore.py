"""Build data for the backup-restore ui_drive scenario.

The copied app holds a live account, a custom backup folder containing an
older backup, and its local settings. The run folder holds a distinct backup
for the native Open dialog. Writes stay inside UI_DRIVE_APP_DIR and
UI_DRIVE_OUT_DIR.
"""
import json
import os
import shutil
import sys
import time

app_dir = os.environ["UI_DRIVE_APP_DIR"]
out_dir = os.environ["UI_DRIVE_OUT_DIR"]
sys.path.insert(0, app_dir)

from app import config, db  # noqa: E402
from app.api import Api  # noqa: E402

OLDER_BACKUP = "balancer_20260101_090000.db"
PICKED_BACKUP = "picked_backup.db"


def make_database(path, account_name, transactions):
    """Create a valid database with one account and the given transactions."""
    conn = db.open_db(path)
    api = Api("ui-check")
    api.set_conn(conn)
    api.set_db_path(path)
    account = api.create_account(account_name, "500.00", "2026-01-01")
    for date, payee, amount, kind in transactions:
        api.add_transaction(account["account"]["id"], date, payee, "", "", amount, kind)
    conn.commit()
    conn.close()


live_path = os.path.join(app_dir, config.DB_FILENAME)
custom_backup_dir = os.path.join(app_dir, "fixture-backups")
default_backup_dir = os.path.join(app_dir, config.BACKUP_DIRNAME)
os.makedirs(custom_backup_dir, exist_ok=True)
os.makedirs(default_backup_dir, exist_ok=True)
make_database(live_path, "Live Checking", [("2026-01-02", "Groceries", "40.00", "withdraw")])
shutil.copy2(live_path, os.path.join(custom_backup_dir, OLDER_BACKUP))
shutil.copy2(live_path, os.path.join(default_backup_dir, OLDER_BACKUP))

# Make the live data differ after the older backup has been taken.
conn = db.open_db(live_path)
api = Api("ui-check")
api.set_conn(conn)
api.set_db_path(live_path)
api.add_transaction(1, "2026-01-03", "Paycheck", "", "", "100.00", "deposit")
conn.commit()
conn.close()

with open(os.path.join(app_dir, "simple_account_balancer.pref"), "w", encoding="utf-8") as prefs:
    json.dump({"backup_folder": custom_backup_dir, "backup_keep": 5}, prefs)

picked_path = os.path.join(out_dir, PICKED_BACKUP)
make_database(picked_path, "Picked Checking", [("2026-02-01", "Picked transaction", "12.34", "deposit")])

print(json.dumps({
    "custom_backup_dir": custom_backup_dir,
    "older_backup": OLDER_BACKUP,
    "picked_backup": PICKED_BACKUP,
}), flush=True)
while True:
    time.sleep(60)
