"""ui_drive fixture for the scroll-contain scenario. Builds a live database in
the copied app folder with one account and enough transactions inside the last
90 days that the register list scrolls. Writes only inside UI_DRIVE_APP_DIR."""
import datetime
import json
import os
import sys
import time

app_dir = os.environ["UI_DRIVE_APP_DIR"]
sys.path.insert(0, app_dir)

from app.api import Api  # noqa: E402
from app import config, db  # noqa: E402

ROW_COUNT = 120


def build():
    """Create the database and a long run of recent transactions."""
    db_path = os.path.join(app_dir, config.DB_FILENAME)
    conn = db.open_db(db_path)
    api = Api("ui-check")
    api.set_conn(conn)
    api.set_db_path(db_path)
    today = datetime.date.today()
    start = (today - datetime.timedelta(days=200)).isoformat()
    cfg = api.create_account("Checking", "5000.00", start)
    account_id = cfg["account"]["id"]
    for i in range(ROW_COUNT):
        day = (today - datetime.timedelta(days=i % 89)).isoformat()
        result = api.add_transaction(account_id, day, f"Payee {i + 1}", "", "", "1.00", "withdraw")
        if not result.get("ok"):
            raise RuntimeError(f"could not add row {i + 1}: {result}")
    conn.commit()
    return conn, {"account_id": account_id, "rows": ROW_COUNT}


if __name__ == "__main__":
    conn, facts = build()
    conn.close()
    print(json.dumps(facts), flush=True)
    while True:
        time.sleep(60)
