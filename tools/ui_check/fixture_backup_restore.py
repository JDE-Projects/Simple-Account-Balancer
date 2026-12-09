"""Build data for the backup-restore ui_drive scenario."""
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
PRERESTORE_BACKUP = "balancer_prerestore_20260102_090000.db"
PICKED_BACKUP = "picked_backup.db"
OLD_FOLDER_BACKUP = "balancer_20251215_090000.db"

def make_database(path, account_name, transactions):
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
backups_dir = os.path.join(app_dir, config.BACKUP_DIRNAME)
old_backup_dir = os.path.join(app_dir, "old-backups")
os.makedirs(backups_dir, exist_ok=True)
os.makedirs(old_backup_dir, exist_ok=True)
make_database(live_path, "Live Checking", [("2026-01-02", "Groceries", "40.00", "withdraw")])
for name in (OLDER_BACKUP, PRERESTORE_BACKUP):
    shutil.copy2(live_path, os.path.join(backups_dir, name))
shutil.copy2(live_path, os.path.join(old_backup_dir, OLDER_BACKUP))
shutil.copy2(live_path, os.path.join(old_backup_dir, OLD_FOLDER_BACKUP))

conn = db.open_db(live_path)
api = Api("ui-check")
api.set_conn(conn)
api.set_db_path(live_path)
api.add_transaction(1, "2026-01-03", "Paycheck", "", "", "100.00", "deposit")
conn.commit()
conn.close()

missing_saved_path = os.path.join(app_dir, "missing-saved-copy.db")
with open(os.path.join(app_dir, "simple_account_balancer.pref"), "w", encoding="utf-8") as prefs:
    json.dump({"backup_folder": old_backup_dir, "last_manual_backup": {"path": missing_saved_path, "created_at": "2026-01-04T10:30:00"}}, prefs)

picked_path = os.path.join(out_dir, PICKED_BACKUP)
make_database(picked_path, "Picked Checking", [("2026-02-01", "Picked transaction", "12.34", "deposit")])
print(json.dumps({"old_backup_dir": old_backup_dir, "missing_saved_path": missing_saved_path}), flush=True)
while True:
    time.sleep(60)
