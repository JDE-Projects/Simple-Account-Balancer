"""ui_drive fixture for the focus-ring scenario.

Creates enough accounts to scroll the header switcher and enough transactions
in the active account to scroll the register. Writes only inside UI_DRIVE_APP_DIR.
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


def build():
    """Create the account and transaction fixture and return stable facts."""
    db_path = os.path.join(app_dir, config.DB_FILENAME)
    conn = db.open_db(db_path)
    api = Api("ui-check")
    api.set_conn(conn)
    api.set_db_path(db_path)
    today = datetime.date.today().isoformat()
    accounts = []
    for number in range(1, 13):
        account = api.create_account(f"Focus Account {number}", "100.00", "2026-01-01")["account"]
        accounts.append({"id": account["id"], "name": account["name"]})
    active = accounts[-1]
    for number in range(40):
        result = api.add_transaction(
            active["id"], today, f"Focus transaction {number + 1}", "", "", "1.00", "deposit"
        )
        if not result.get("ok"):
            raise RuntimeError(f"could not create transaction: {result}")
    conn.commit()
    return conn, {"accounts": accounts, "active_account": active, "transactions": 40}


if __name__ == "__main__":
    conn, facts = build()
    conn.close()
    print(json.dumps(facts), flush=True)
    while True:
        time.sleep(60)
