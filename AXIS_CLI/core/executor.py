# MAC OS VERSION

import subprocess, sys, os, json, time
from pathlib import Path
from unittest import case

APP_FILE = Path(__file__).resolve().parents[1] / "apps.json"
def scan_apps():
    app_dirs = ["/Applications", "/System/Applications", os.path.expanduser("~/Applications")]
    app_data = {}
    for directory in app_dirs:
        if not os.path.exists(directory):
            continue
        for item in os.listdir(directory):
            if item.endswith(".app"):
                app_name = item.replace(".app", "")
                key = app_name.lower()
                app_data[key] = app_name
    # Save to JSON file
    with open(APP_FILE, "w") as f:
        json.dump(app_data, f, indent=4)
    return f"Saved {len(app_data)} apps to {APP_FILE}"

def load_apps():
    if not os.path.exists(APP_FILE):
        scan_apps()
    with open(APP_FILE, "r") as f:
        return json.load(f)

def is_app_running(app_name):
    result = subprocess.run(
        ["osascript", "-e", f'tell application "System Events" to {app_name} contain {app_name}'],
        capture_output=True,
        text=True
    )
    return "true" in result.stdout.lower()

def open_app(app_key):
    apps = load_apps()
    app_name = apps.get(app_key.lower())

    if not app_name:
        return f"App '{app_key}' not found"

    if is_app_running(app_name):
        return f"{app_name} is already open"

    subprocess.run(["open", "-a", app_name])
    return f"Opened {app_name}."

def close_app(app_key):
    apps = load_apps()
    app_name = apps.get(app_key.lower())

    if not app_name:
        return f"App '{app_key}' not found"

    # Graceful close
    subprocess.run(["osascript", "-e", f'tell application "{app_name}" to quit' ])
    return f"Closed {app_name}."

def executor_handler(input):
    if input.startswith("open"):
        name = input[5:]
        return open_app(name)
    elif input.startswith("close"):
        name = input[6:]
        return close_app(name)
    elif input.startswith("desktop"):
        if len(input) == 7:
            number = 1
        else:
            number = int(input[8:])
        return switch_desktop(number)
    elif input.startswith("mute"):
        return mute()
    elif input.startswith("unmute"):
        return unmute()
    elif input.startswith("volume"):
        level = int(input[7:])
        return set_volume(level)
    elif input.startswith("increase volume"):
        clicks = int(input[16:])
        return set_volume(clicks)
    elif input.startswith("decrease volume"):
        clicks = int(input[16:])
        return set_volume(clicks)

# VOLUME COMMANDS
def set_volume(level):
    if not 0 <= level <= 100:
        return "Volume must be between 0 and 100"
    subprocess.run(["osascript", "-e", f"set volume output volume {level}" ])
    return f"Volume set to {level}%."

def get_volume():
    result = subprocess.run(["osascript", "-e", "output volume of (get volume settings)"], capture_output=True, text=True)
    return f"Current volume: {result.stdout.strip()}%."

def inc_volume(clicks):
    if not 0 <= clicks <= 16:
        return "Clicks must be between 0 and 16"
    volume = subprocess.run(["osascript", "-e", "output volume of (get volume settings)"], capture_output=True)
    subprocess.run(["osascript", "-e", f"set volume output volume {volume + (6.25 * clicks)}"])
    return f"Volume increased to {volume + (6.25 * clicks)}."

def dec_volume(clicks):
    if not 0 <= clicks <= 16:
        return "Clicks must be between 0 and 16"
    volume = subprocess.run(["osascript", "-e", "output volume of (get volume settings)"], capture_output=True)
    subprocess.run(["osascript", "-e", f"set volume output volume {volume - (6.25 * clicks)}"])
    return f"Volume increased to {volume - (6.25 * clicks)}."

def mute():
    subprocess.run(["osascript", "-e", "set volume with output muted"])
    return "Volume muted."

def unmute():
    subprocess.run(["osascript", "-e", "set volume without output muted"])
    return "Volume unmuted."

def switch_desktop(number):
    subprocess.run(["osascript", "-e", f'tell application "System Events" to key code {number + 17} using control down'])
    return f"Switched to desktop {number}."
