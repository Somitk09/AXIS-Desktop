"""Pure helpers for the task views (no Qt): grouping and wording."""

GROUPS = (("Overdue", lambda t: t["urgency"] == "overdue"),
          ("Today", lambda t: t["urgency"] == "today"),
          ("Upcoming", lambda t: t["due"] is not None and t["urgency"] in ("soon", "later")),
          ("Anytime", lambda t: t["due"] is None))


def group_open(items):
    """-> [(label, [tasks])] in display order, empty groups dropped. Input order (priority, due) is kept."""
    out = []
    for label, test in GROUPS:
        members = [t for t in items if test(t)]
        if members:
            out.append((label, members))
    return out


def entries(open_items, done_items, mode):
    """Flatten into the keyed rows the list renders: ('h', label) headers and ('t', id) tasks."""
    rows = []
    if mode == "open":
        for label, members in group_open(open_items):
            rows.append((("h", label), {"label": label, "count": len(members)}))
            rows += [(("t", t["id"]), t) for t in members]
    else:
        if done_items:
            rows.append((("h", "Completed"), {"label": "Completed", "count": len(done_items)}))
        rows += [(("t", t["id"]), t) for t in done_items]
    return rows


def shorten(text, n=34):
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def toggle_action(task, done):
    """(command, undo command, toast message) for ticking / unticking a task."""
    if done:
        return f"todo done {task['id']}", f"todo undone {task['id']}", f"Completed “{shorten(task['text'])}”"
    return f"todo undone {task['id']}", f"todo done {task['id']}", f"Reopened “{shorten(task['text'])}”"


def delete_action(task):
    return f"todo rm {task['id']}", "todo undo", f"Removed “{shorten(task['text'])}”"


def greeting(hour, name):
    part = "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 18 else "evening"
    return f"Good {part}, {name}" if name else f"Good {part}"


def summary(todos, project_name):
    c = todos["counts"]
    bits = []
    if c["overdue"]:
        bits.append(f"{c['overdue']} overdue")
    if c["open"] and not c["overdue"]:
        bits.append(f"{c['open']} task{'s' if c['open'] != 1 else ''} open")
    elif c["open"]:
        bits.append(f"{c['open']} open")
    if not c["open"]:
        bits.append("Nothing open")
    if project_name:
        bits.append(f"{project_name} is active")
    return " · ".join(bits)
