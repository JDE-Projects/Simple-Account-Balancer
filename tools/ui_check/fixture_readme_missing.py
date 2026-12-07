"""Report whether README.txt is absent in the copied app folder without deleting it."""
import json
import os
import time

app_dir = os.environ["UI_DRIVE_APP_DIR"]
readme_absent = not os.path.exists(os.path.join(app_dir, "README.txt"))
print(json.dumps({"readme_absent": readme_absent}), flush=True)
while True:
    time.sleep(60)
