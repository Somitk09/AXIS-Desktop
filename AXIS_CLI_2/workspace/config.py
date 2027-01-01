"""Where AXIS keeps your projects, plus small OS helpers.

Projects live in ~/AXIS_Projects by default. Set AXIS_PROJECTS_DIR to move them
(e.g. to a synced folder or a mounted drive on the Proxmox server).
"""
import os
import subprocess
import sys
from pathlib import Path


class WorkspaceError(Exception):
    """User-facing problem with a project or file operation."""


def projects_root():
    root = Path(os.environ.get("AXIS_PROJECTS_DIR") or "~/AXIS_Projects").expanduser()
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise WorkspaceError(f"can't use projects folder {root} ({exc.strerror})")
    return root


def display_path(path):
    """Show paths with ~ for the home directory."""
    path = Path(path)
    if os.environ.get("AXIS_WEB_MODE"):
        root = projects_root()
        try:
            relative = path.resolve().relative_to(root.resolve())
            return f"Your AXIS workspace/{relative.as_posix()}"
        except ValueError:
            return "Your AXIS workspace"
    path = str(path)
    home = str(Path.home())
    return "~" + path[len(home):] if path.startswith(home) else path


def open_path(path):
    """Open a file/folder with the OS default app. Skipped if AXIS_NO_OPEN is set."""
    if os.environ.get("AXIS_NO_OPEN"):
        return False
    try:
        if sys.platform == "darwin":
            subprocess.run(["open", str(path)], check=False)
        elif sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            subprocess.run(["xdg-open", str(path)], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False
