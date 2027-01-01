"""Dashboard data: one cheap snapshot of projects, activity, files and AXIS's own state."""
import os
from datetime import date, datetime, timedelta
from pathlib import Path

from workspace import config
from workspace.registry import Registry
from workspace.todos import TodoStore, describe_due

HEATMAP_DAYS = 84  # 12 weeks
FILE_LIMIT = 12


def recent_files(folder, limit=FILE_LIMIT):
    """Newest-modified regular files under a project folder (hidden and cache dirs skipped)."""
    out = []
    if not folder.exists():
        return out
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "__pycache__"]
        for f in filenames:
            if f.startswith("."):
                continue
            p = Path(dirpath) / f
            try:
                out.append((p.stat().st_mtime, p))
            except OSError:
                continue
    out.sort(key=lambda t: -t[0])
    return [p for _, p in out[:limit]]


def _todo_dict(t, today):
    label, urgency = describe_due(t.due, today) if t.due else ("", "none")
    return {"id": t.id, "text": t.text, "priority": t.priority, "project": t.project_name, "done": t.done,
            "due": t.due.isoformat() if t.due else None, "due_label": label, "urgency": urgency,
            "completed": t.completed}


def snapshot():
    root = config.projects_root()
    with Registry(root) as reg:
        current = reg.current()
        projects = []
        for p in reg.list_projects():
            comps = reg.components(p)
            projects.append({"number": p.number, "name": p.name, "slug": p.slug, "mk": p.mk_label,
                             "hours": p.hours, "folder": p.folder, "created": p.created,
                             "components": len(comps), "component_names": comps, "description": p.description})
        today = date.today()
        store = TodoStore(reg)
        todos = {"open": [_todo_dict(t, today) for t in store.list(None, True, "open", 150)],
                 "done": [_todo_dict(t, today) for t in store.list(None, True, "done", 25)],
                 "counts": store.counts(None, True, today)}
        counts = reg.activity_counts(HEATMAP_DAYS)
        recent = reg.recent_activity(8)
        files = recent_files(root / current.folder) if current else []
        file_count = sum(1 for f in (root / current.folder).rglob("*") if f.is_file()) if current else 0
    return {"root": root, "projects": projects, "current": current.slug if current else None,
            "current_name": current.name if current else None,
            "current_mk": current.mk_label if current else None,
            "current_hours": current.hours if current else 0.0,
            "heatmap": counts, "recent": recent, "files": files, "file_count": file_count, "todos": todos}


def heatmap_grid(counts, today=None, days=HEATMAP_DAYS):
    """-> (columns, max) where columns is a list of 7-long lists (Mon..Sun) of counts or None (future/blank)."""
    today = today or datetime.now().date()
    start = today - timedelta(days=days - 1)
    start -= timedelta(days=start.weekday())  # align to Monday
    cols, day, peak = [], start, 0
    while day <= today:
        col = []
        for _ in range(7):
            if day > today:
                col.append(None)
            else:
                n = counts.get(day.isoformat(), 0)
                peak = max(peak, n)
                col.append(n)
            day += timedelta(days=1)
        cols.append(col)
    return cols, peak
