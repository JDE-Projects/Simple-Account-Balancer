"""ui_drive fixture for the accounts scenario.

Creates three accounts in the copied app folder. Checking is created last, so
it is active when the app opens. Writes only inside UI_DRIVE_APP_DIR.
"""
import datetime
import json
import os
import sys
import time

app_dir = os.environ["UI_DRIVE_APP_DIR"]
sys.path.insert(0, app_dir)

from app.api import Api  # noqa: E402
from app import config, db  # noqa: E402


def _create_transactions(api, account_id, count, today):
    for number in range(count):
        result = api.add_transaction(
            account_id, today, f"Fixture transaction {number + 1}", "", "", "1.00", "deposit"
        )
        if not result.get("ok"):
            raise RuntimeError(f"could not create transaction: {result}")


def build():
    """Build the ordered account fixture and return its stable facts."""
    db_path = os.path.join(app_dir, config.DB_FILENAME)
    conn = db.open_db(db_path)
    api = Api("ui-check")
    api.set_conn(conn)
    api.set_db_path(db_path)
    today = datetime.date.today().isoformat()

    savings = api.create_account("Savings", "2500.00", "2026-01-01")["account"]
    _create_transactions(api, savings["id"], 2, today)
    credit_union = api.create_account("Credit Union", "300.00", "2026-01-01")["account"]
    checking = api.create_account("Checking", "1200.00", "2026-01-01")["account"]
    _create_transactions(api, checking["id"], 4, today)
    conn.commit()
    return conn, {
        "savings_id": savings["id"],
        "credit_union_id": credit_union["id"],
        "checking_id": checking["id"],
        "starting_cents": {"Savings": 250000, "Credit Union": 30000, "Checking": 120000},
    }


if __name__ == "__main__":
    conn, facts = build()
    conn.close()
    print(json.dumps(facts), flush=True)
    while True:
        time.sleep(60)
