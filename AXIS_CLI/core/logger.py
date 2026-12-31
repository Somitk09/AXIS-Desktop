import os
from datetime import datetime
from pathlib import Path

LOG_DIR = Path(os.environ.get("AXIS_LOG_DIR") or Path(__file__).resolve().parents[1] / ".axis_state" / "logs")
LOG_FILE = LOG_DIR / "axis_log.txt"

os.makedirs(LOG_DIR, exist_ok=True)

def log_event(user_input: str, axis_output: str):
    timestamp = datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
    entry = f"{timestamp} USER: {user_input}\n{timestamp} AXIS: {axis_output}\n\n"
    with open(LOG_FILE, "a") as f:
        f.write(entry)

def boot_log():
    timestamp = datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
    with open(LOG_FILE, "a") as f:
        f.write(" --- BOOTING AXIS: " + timestamp + " ---\n\n")

def exit_log():
    timestamp = datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
    with open(LOG_FILE, "a") as f:
        f.write(" --- SHUTTING DOWN AXIS: " + timestamp + " ---\n\n")
