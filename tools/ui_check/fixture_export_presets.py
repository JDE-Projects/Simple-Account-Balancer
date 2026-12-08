"""ui_drive fixture for the export-presets scenario. Creates one account and
transactions inside and outside last month. Writes only inside UI_DRIVE_APP_DIR."""
import datetime
import json
import os
import sys
import time

app_dir = os.environ["UI_DRIVE_APP_DIR"]
sys.path.insert(0, app_dir)

from app.api import Api  # noqa: E402
from app import config, db  # noqa: E402
from app.services.export import calendar_preset_range, describe_export_range  # noqa: E402

db_path = os.path.join(app_dir, config.DB_FILENAME)
conn = db.open_db(db_path)
api = Api("ui-check")
api.set_conn(conn)
api.set_db_path(db_path)
account = api.create_account("Checking", "100.00", datetime.date.today().isoformat())["account"]
last_month_from, last_month_to = calendar_preset_range("LastMonth", datetime.date.today())
outside_last_month = (datetime.date.fromisoformat(last_month_to) + datetime.timedelta(days=1)).isoformat()
conn.executemany(
    "INSERT INTO transactions "
    "(account_id, date, payee, category, notes, amount_cents, cleared, estimated, sort_key, created_at) "
    "VALUES (?, ?, ?, '', '', 100, 0, 0, ?, ?)",
    [
        (account["id"], last_month_from, "Start", 1, last_month_from),
        (account["id"], last_month_to, "End", 2, last_month_to),
        (account["id"], outside_last_month, "Outside", 3, outside_last_month),
    ],
)
expected_range_text, _ = describe_export_range(last_month_from, last_month_to, 2)
conn.commit()
conn.close()
print(json.dumps({"account_id": account["id"], "expected_range_text": expected_range_text}), flush=True)
while True:
    time.sleep(60)
