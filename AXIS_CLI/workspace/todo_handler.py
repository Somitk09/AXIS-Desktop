"""`todo` commands: capture fast, see what's due, tick things off.

    todo order servos !high due friday #lamp      add (a bare `todo <text>` also adds)
    todo                                          what's on the list (this project + inbox)
    todo done 3 | todo done servos                complete by number or by words
    todo list all|today|overdue|week|done|inbox|<project>
    todo undone 3 · rm 3 · edit 3 <text> · due 3 fri · pri 3 high · clear · undo
"""
import re
from datetime import date

from workspace import config
from workspace.config import WorkspaceError
from workspace.registry import Registry
from workspace.todos import PRIORITY_NAMES, Todo, TodoStore, describe_due, fmt_date, parse_add, parse_due

USAGE = """To-do commands:
  todo <task> [!high|!low] [due fri|tomorrow|+3d|12/20] [#project]    add a task (also: todo add ...)
  todo                          show open tasks (active project + inbox)
  todo list all|today|overdue|week|done|inbox|<project>
  todo done <n|words> ...       complete (e.g. todo done 3   or   todo done servos)
  todo undone <n>               reopen
  todo edit <n> <new text>      change text / priority / due / project in one go
  todo due <n> <date|none>      todo pri <n> high|normal|low
  todo rm <n> ...               remove     todo clear     remove all completed
  todo undo                     bring back the last removal"""

SUBCOMMANDS = {
    "add": "add", "new": "add", "+": "add",
    "list": "list", "ls": "list", "show": "list", "view": "list",
    "done": "done", "x": "done", "check": "done", "finish": "done", "complete": "done", "finished": "done",
    "undone": "undone", "reopen": "undone", "uncheck": "undone",
    "rm": "rm", "remove": "rm", "del": "rm", "delete": "rm",
    "edit": "edit", "due": "due", "pri": "pri", "priority": "pri",
    "clear": "clear", "undo": "undo", "help": "help",
}


def _today():
    return date.today()


def handle_todo(raw):
    parts = raw.strip().split(None, 1)
    rest = parts[1].strip() if len(parts) > 1 else ""
    first, _, tail = rest.partition(" ")
    sub = SUBCOMMANDS.get(first.lower()) if first else "list"
    if sub is None:
        sub, tail = "add", rest          # `todo order servos` just adds
    try:
        with Registry() as reg:
            return _dispatch(reg, TodoStore(reg), sub, tail.strip())
    except WorkspaceError as exc:
        return f"To-do error: {exc}"


# ------------------------------------------------------------------ helpers
def _scope(reg, ref):
    """-> (project_ids | None, include_inbox, label)"""
    ref = (ref or "here").strip().lower()
    if ref == "here":
        cur = reg.current()
        return ([cur.id] if cur else []), True, (cur.name if cur else "Inbox")
    if ref in ("all", "everything"):
        return None, True, "All projects"
    if ref == "inbox":
        return [], True, "Inbox"
    p = reg.resolve(ref)
    return [p.id], False, p.name


def _ids(text):
    return [int(n) for n in re.findall(r"#?(\d+)", text)] if re.fullmatch(r"(?:\s*#?\d+[\s,]*)+", text) else None


def _priority(word):
    w = word.strip().lower().lstrip("!")
    return {"high": 1, "urgent": 1, "h": 1, "1": 1, "normal": 2, "n": 2, "2": 2, "med": 2, "low": 3, "l": 3, "3": 3}.get(w)


def _line(t, today, with_project=False):
    mark = "x" if t.done else " "
    pri = "!" if t.priority == 1 else ("." if t.priority == 3 else " ")
    label, urgency = describe_due(t.due, today)
    due = ""
    if t.due and not t.done:
        due = f"   {'OVERDUE ' if urgency == 'overdue' else 'due '}{label if urgency != 'overdue' else label.replace('overdue ', '')}"
        if urgency == "overdue":
            due += f" ({fmt_date(t.due)})"
    where = f"   [{t.project_name or 'inbox'}]" if with_project else ""
    return f"{t.id:>4} {pri}[{mark}] {t.text}{due}{where}"


def render(items, label, today, state="open", show_projects=False):
    if not items:
        if state == "done":
            return "Nothing completed yet."
        return f"{label}: nothing to do. Add one:  todo order servos due friday"
    groups = {}
    for t in items:
        groups.setdefault(t.project_name or "Inbox", []).append(t)
    names = sorted(groups, key=lambda n: (n == "Inbox", n.lower()))
    lines = []
    for name in names:
        group = groups[name]
        count = f"{len(group)} {'done' if state == 'done' else 'open'}"
        lines.append(f"{name} ({count})")
        lines += [_line(t, today) for t in group]
    return "\n".join(lines)


def _meta(t, today):
    bits = [PRIORITY_NAMES[t.priority]] if t.priority != 2 else []
    if t.due:
        bits.append("due " + fmt_date(t.due))
    bits.append(t.project_name or "inbox")
    return "  [" + " · ".join(bits) + "]"


def _project_for(reg, ref):
    """#tag -> project id (None = inbox). Unknown project -> error rather than a silent inbox item."""
    if ref is None:
        cur = reg.current()
        return cur.id if cur else None
    if ref in ("inbox", "none"):
        return None
    return reg.resolve(ref).id


def _pick(store, reg, args, state="open"):
    """Resolve '3 4' or 'servo wiring' to tasks. Raises WorkspaceError with a helpful message."""
    ids = _ids(args)
    if ids is not None:
        found, missing = [], []
        for i in ids:
            t = store.get(i)
            (found if t else missing).append(t or i)
        if missing:
            raise WorkspaceError(f"no task numbered {', '.join('#' + str(m) for m in missing)}")
        return found
    pids, inbox, _ = _scope(reg, "here")
    matches = store.find(args, pids, inbox, state) or store.find(args, None, True, state)
    if not matches:
        raise WorkspaceError(f"no open task matches '{args}'. Try: todo list all")
    if len(matches) > 1:
        shown = "\n".join(_line(t, _today(), True) for t in matches[:6])
        raise WorkspaceError(f"'{args}' matches {len(matches)} tasks, use a number:\n{shown}")
    return matches


# ----------------------------------------------------------------- commands
def _dispatch(reg, store, sub, args):
    today = _today()
    if sub == "help":
        return USAGE

    if sub == "add":
        if not args:
            return "What's the task? e.g.  todo order servos due friday !high"
        p = parse_add(args, today)
        if not p.text:
            raise WorkspaceError("that task has no text")
        pid = _project_for(reg, p.project)
        tid = store.add(p.text, pid, p.priority, p.due)
        return f"Added #{tid}: {p.text}{_meta(store.get(tid), today)}"

    if sub == "list":
        state, due_filter, scope_ref = "open", None, []
        for w in args.split():
            lw = w.lower()
            if lw in ("done", "completed", "finished"):
                state = "done"
            elif lw in ("today", "overdue", "week", "soon"):
                due_filter = lw
            else:
                scope_ref.append(w)
        pids, inbox, label = _scope(reg, " ".join(scope_ref) or "here")
        items = store.list(pids, inbox, state, limit=60 if state == "done" else 200)
        if due_filter:
            horizon = {"today": 0, "overdue": -1, "week": 7, "soon": 3}[due_filter]
            keep = (lambda t: t.due and t.due < today) if due_filter == "overdue" else \
                   (lambda t: t.due and t.due <= today.fromordinal(today.toordinal() + horizon))
            items = [t for t in items if keep(t)]
            label += f" · {due_filter}"
        out = render(items, label, today, state)
        if state == "open" and items:
            c = store.counts(pids, inbox, today)
            tail = [f"{c['overdue']} overdue"] if c["overdue"] else []
            if c["done_today"]:
                tail.append(f"{c['done_today']} done today")
            if tail:
                out += "\n" + " · ".join(tail)
        return out

    if sub in ("done", "undone"):
        if not args:
            return f"Which task? e.g.  todo {sub} 3   or   todo {sub} servos"
        picked = _pick(store, reg, args, "open" if sub == "done" else "done")
        lines = []
        for t in picked:
            if sub == "done" and t.done:
                lines.append(f"#{t.id} was already done")
                continue
            store.set_done(t.id, sub == "done")
            if sub == "done" and t.project_id:
                proj = reg.get_by_id(t.project_id)
                if proj:
                    reg.log(proj, f"Completed task: {t.text}")
            lines.append(f"{'Done' if sub == 'done' else 'Reopened'} #{t.id}: {t.text}")
        pids, inbox, label = _scope(reg, "here")
        left = store.counts(pids, inbox, today)["open"]
        lines.append(f"{left} open in {label}" if left else f"All clear in {label}. Nice.")
        return "\n".join(lines)

    if sub == "rm":
        if not args:
            return "Which task? e.g.  todo rm 3"
        picked = _pick(store, reg, args, "open")
        store.delete([t.id for t in picked])
        return "\n".join(f"Removed #{t.id}: {t.text}" for t in picked) + "\n(todo undo brings it back)"

    if sub == "clear":
        pids, inbox, label = _scope(reg, args or "here")
        done = store.list(pids, inbox, "done", limit=1000)
        if not done:
            return f"No completed tasks in {label}."
        store.delete([t.id for t in done])
        return f"Cleared {len(done)} completed task{'s' if len(done) != 1 else ''} from {label}. (todo undo restores them)"

    if sub == "undo":
        restored = store.restore_last()
        if not restored:
            return "Nothing to undo."
        return "Restored:\n" + "\n".join(f"  #{t.id} {t.text}" for t in restored)

    if sub == "edit":
        head, _, body = args.partition(" ")
        if not head.isdigit() or not body.strip():
            return "Usage: todo edit <n> <new text> [!high] [due fri] [#project]"
        t = store.get(int(head))
        if not t:
            raise WorkspaceError(f"no task numbered #{head}")
        p = parse_add(body, today)
        store.update(t.id, text=p.text or None, priority=p.priority if p.explicit_priority else None,
                     due=p.due if p.due else ..., project_id=_project_for(reg, p.project) if p.project else ...)
        return f"Updated #{t.id}: {store.get(t.id).text}{_meta(store.get(t.id), today)}"

    if sub == "due":
        head, _, when = args.partition(" ")
        if not head.isdigit() or not when.strip():
            return "Usage: todo due <n> <date|none>   e.g. todo due 3 friday"
        t = store.get(int(head))
        if not t:
            raise WorkspaceError(f"no task numbered #{head}")
        if when.strip().lower() in ("none", "clear", "no"):
            store.update(t.id, due=None)
            return f"Cleared the due date on #{t.id}."
        d = parse_due(when, today)
        if not d:
            raise WorkspaceError(f"couldn't read '{when}' as a date. Try: tomorrow, fri, +3d, 12/20")
        store.update(t.id, due=d)
        return f"#{t.id} is due {fmt_date(d)}."

    if sub == "pri":
        head, _, level = args.partition(" ")
        pr = _priority(level) if level else None
        if not head.isdigit() or pr is None:
            return "Usage: todo pri <n> high|normal|low"
        t = store.get(int(head))
        if not t:
            raise WorkspaceError(f"no task numbered #{head}")
        store.update(t.id, priority=pr)
        return f"#{t.id} is now {PRIORITY_NAMES[pr]} priority."
    return USAGE
