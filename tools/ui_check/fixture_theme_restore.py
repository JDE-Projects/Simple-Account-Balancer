"""ui_drive fixture for the theme-restore scenario. Saves the light theme in
the copied preference file before the app starts, as a previous session that
chose Light would have left it. Writes only inside UI_DRIVE_APP_DIR."""
import json
import os
import time

app_dir = os.environ["UI_DRIVE_APP_DIR"]
path = os.path.join(app_dir, "simple_account_balancer.pref")
with open(path, "w", encoding="utf-8") as f:
    json.dump({"theme": "light"}, f)

print(json.dumps({"saved_theme": "light"}), flush=True)
while True:
    time.sleep(60)
