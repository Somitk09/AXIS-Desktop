import os
from datetime import datetime

LOG_DIR = os.environ.get("AXIS_LOG_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".axis_state", "logs"))
LOG_FILE = os.path.join(LOG_DIR, "axis_log.txt")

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