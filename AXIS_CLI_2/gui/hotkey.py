"""Optional global hotkey (needs `pip install pynput`; on macOS grant Accessibility permission).
Without it the tray icon and `python -m gui` still summon the window."""
import os

DEFAULT_COMBO = "<ctrl>+<alt>+<space>"


def combo():
    return os.environ.get("AXIS_HOTKEY", DEFAULT_COMBO)


def start(callback):
    """Returns a running listener, or None if pynput is unavailable or refused."""
    try:
        from pynput import keyboard
        listener = keyboard.GlobalHotKeys({combo(): callback})
        listener.daemon = True
        listener.start()
        return listener
    except Exception:
        return None
