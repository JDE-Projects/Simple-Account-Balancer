"""Hold the copied dark-theme preference file open so Settings saves fail."""
import json
import os
import time

app_dir = os.environ["UI_DRIVE_APP_DIR"]
path = os.path.join(app_dir, "simple_account_balancer.pref")
with open(path, "w", encoding="utf-8") as f:
    json.dump({"theme": "dark"}, f)

held = open(path, "rb")  # noqa: SIM115 - the open handle intentionally blocks replacement.
print(json.dumps({"pref_held": True}), flush=True)
while True:
    time.sleep(60)
