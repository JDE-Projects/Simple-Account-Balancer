"""ui_drive fixture for the summary scenario. Builds a live database in the
copied app folder with one account and six full months of Groceries spending
whose monthly totals sit close to their average, so the average line crosses
the column amounts. Dates are relative to today. Writes only inside
UI_DRIVE_APP_DIR."""
import datetime
import json
import os
import sys
import time

app_dir = os.environ["UI_DRIVE_APP_DIR"]
sys.path.insert(0, app_dir)

from app.api import Api  # noqa: E402
from app import config, db  # noqa: E402

GROCERY_TOTALS = ("230.10", "236.67", "224.28", "250.64", "237.96", "306.00")


def _month_start(today, months_back):
    number = today.year * 12 + today.month - 1 - months_back
    return datetime.date(number // 12, number % 12 + 1, 1)


def build():
    """Create the account and six months of spending; return the facts."""
    db_path = os.path.join(app_dir, config.DB_FILENAME)
    conn = db.open_db(db_path)
    api = Api("ui-check")
    api.set_conn(conn)
    api.set_db_path(db_path)
    today = datetime.date.today()
    start = _month_start(today, 7).isoformat()
    account_id = api.create_account("Checking", "5000.00", start)["account"]["id"]
    for index, total in enumerate(GROCERY_TOTALS):
        day = _month_start(today, 6 - index).replace(day=10).isoformat()
        api.add_transaction(account_id, day, "Fresh Market", "Groceries", "", total, "withdraw")
        api.add_transaction(account_id, day, "Quick Fuel", "Gas", "", "40.00", "withdraw")
    deposit_day = _month_start(today, 1).replace(day=12).isoformat()
    api.add_transaction(account_id, deposit_day, "Fresh Market", "Groceries", "", "50.00", "deposit")
    conn.commit()
    return conn, {"account_id": account_id, "deposit_cents": 5000}


if __name__ == "__main__":
    conn, facts = build()
    conn.close()
    print(json.dumps(facts), flush=True)
    while True:
        time.sleep(60)
