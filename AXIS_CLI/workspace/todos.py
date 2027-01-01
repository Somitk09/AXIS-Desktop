"""To-do storage and parsing (pure Python + the registry's SQLite connection).

A task has: text, priority (1 high / 2 normal / 3 low), an optional due date, and an optional project
(no project = the inbox). Deleting is soft, so 'todo undo' can restore the last removal (or a whole clear).
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS todos (
    id INTEGER PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
    text TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0,
    priority INTEGER NOT NULL DEFAULT 2,
    due TEXT,
    created TEXT NOT NULL,
    completed TEXT,
    deleted_at TEXT
);
"""

MAX_TEXT = 200
PRIORITY_NAMES = {1: "high", 2: "normal", 3: "low"}
WEEKDAYS = {"mon": 0, "monday": 0, "tue": 1, "tues": 1, "tuesday": 1, "wed": 2, "weds": 2, "wednesday": 2,
            "thu": 3, "thur": 3, "thurs": 3, "thursday": 3, "fri": 4, "friday": 4, "sat": 5, "saturday": 5,
            "sun": 6, "sunday": 6}
MONTHS = {m: i for i, names in enumerate(
    ("jan january", "feb february", "mar march", "apr april", "may", "jun june", "jul july", "aug august",
     "sep sept september", "oct october", "nov november", "dec december"), 1) for m in names.split()}


# ------------------------------------------------------------------ dates
def _next_occurrence(month, day, today):
    for year in (today.year, today.year + 1):
        try:
            d = date(year, month, day)
        except ValueError:
            return None
        if d >= today:
            return d
    return None


def parse_due(expr, today=None):
    """'tomorrow', 'fri', 'next week', '+3d', 'in 2 weeks', '2026-12-20', '12/20', 'dec 20' -> date or None."""
    today = today or date.today()
    e = re.sub(r"\s+", " ", expr.strip().lower().rstrip(".!,;"))
    if not e:
        return None
    if e in ("today", "tonight", "eod", "now"):
        return today
    if e in ("tomorrow", "tmrw", "tmr", "tom"):
        return today + timedelta(days=1)
    if e == "next week":
        return today + timedelta(days=7)
    if e in ("weekend", "this weekend"):
        return today + timedelta(days=(5 - today.weekday()) % 7 or 7)
    m = re.fullmatch(r"(?:in )?\+?(\d{1,3}) ?(d|day|days)", e)
    if m:
        return today + timedelta(days=int(m.group(1)))
    m = re.fullmatch(r"(?:in )?\+?(\d{1,2}) ?(w|wk|wks|week|weeks)", e)
    if m:
        return today + timedelta(weeks=int(m.group(1)))
    m = re.fullmatch(r"(?:next |this )?([a-z]+)", e)
    if m and m.group(1) in WEEKDAYS:
        ahead = (WEEKDAYS[m.group(1)] - today.weekday()) % 7
        return today + timedelta(days=ahead or 7)     # a weekday name means the NEXT one
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", e)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.fullmatch(r"(\d{1,2})[-/](\d{1,2})", e)
    if m:
        return _next_occurrence(int(m.group(1)), int(m.group(2)), today)
    m = re.fullmatch(r"([a-z]+) (\d{1,2})(?:st|nd|rd|th)?", e)
    if m and m.group(1) in MONTHS:
        return _next_occurrence(MONTHS[m.group(1)], int(m.group(2)), today)
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)? ([a-z]+)", e)
    if m and m.group(2) in MONTHS:
        return _next_occurrence(MONTHS[m.group(2)], int(m.group(1)), today)
    return None


def fmt_date(d):
    """'Fri 18 Dec' (no platform-specific strftime flags, so it works on Windows too)."""
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"


def describe_due(due, today=None):
    """-> (label, urgency) where urgency is 'overdue' | 'today' | 'soon' | 'later'."""
    today = today or date.today()
    if due is None:
        return "", "later"
    days = (due - today).days
    if days < 0:
        return f"overdue {-days}d", "overdue"
    if days == 0:
        return "today", "today"
    if days == 1:
        return "tomorrow", "soon"
    if days < 7:
        return fmt_date(due), "soon"
    return f"{due.day} {due.strftime('%b')}", "later"


# ----------------------------------------------------------- add parsing
@dataclass
class Parsed:
    text: str
    priority: int = 2
    due: Optional[date] = None
    project: Optional[str] = None   # '#lamp' -> 'lamp'; '#inbox' -> 'inbox'
    explicit_priority: bool = False


_PRI = ((re.compile(r"(?<!\S)!(urgent|high|h|1)\b", re.I), 1), (re.compile(r"(?<!\S)!(low|l|3)\b", re.I), 3),
        (re.compile(r"(?<!\S)!(normal|n|2)\b", re.I), 2))


def parse_add(text, today=None):
    """'order servos !high due friday #lamp' -> Parsed(text='order servos', priority=1, due=<fri>, project='lamp')"""
    today = today or date.today()
    s, priority, project, due, explicit = text.strip(), 2, None, None, False
    for pattern, level in _PRI:
        if pattern.search(s):
            priority, explicit = level, True
            s = pattern.sub("", s)
    m = re.search(r"(?<!\S)#([\w-]+)", s)
    if m:
        project = m.group(1).lower()
        s = s[:m.start()] + s[m.end():]
    m = re.search(r"(?<!\S)@(\S+)", s)                     # @fri  @tomorrow  @12-20
    if m and parse_due(m.group(1), today):
        due = parse_due(m.group(1), today)
        s = s[:m.start()] + s[m.end():]
    if due is None:                                         # "due friday", "by next week" (only if it parses)
        for m in re.finditer(r"\b(?:due|by)\s+(.+)$", s, re.I):
            words = m.group(1).split()
            for n in range(min(3, len(words)), 0, -1):
                d = parse_due(" ".join(words[:n]), today)
                if d:
                    due = d
                    s = s[:m.start()] + " ".join(words[n:]) + " "
                    break
            if due:
                break
    s = re.sub(r"\s+", " ", s).strip(" ,;-")
    return Parsed(s[:MAX_TEXT], priority, due, project, explicit)


# ------------------------------------------------------------------- store
@dataclass
class Todo:
    id: int
    project_id: Optional[int]
    project_name: Optional[str]
    text: str
    done: bool
    priority: int
    due: Optional[date]
    created: str
    completed: Optional[str]

    @property
    def priority_name(self):
        return PRIORITY_NAMES[self.priority]


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _row(r):
    return Todo(r["id"], r["project_id"], r["project_name"], r["text"], bool(r["done"]), r["priority"],
                date.fromisoformat(r["due"]) if r["due"] else None, r["created"], r["completed"])


_STOP = {"the", "a", "an", "my", "task", "item", "as", "done", "to", "of", "on", "and", "for"}


class TodoStore:
    def __init__(self, registry):
        self.conn = registry.conn

    def add(self, text, project_id=None, priority=2, due=None):
        cur = self.conn.execute(
            "INSERT INTO todos (project_id, text, priority, due, created) VALUES (?, ?, ?, ?, ?)",
            (project_id, text, priority, due.isoformat() if due else None, _now()))
        self.conn.commit()
        return cur.lastrowid

    def get(self, todo_id, include_deleted=False):
        sql = ("SELECT t.*, p.name AS project_name FROM todos t LEFT JOIN projects p ON p.id = t.project_id "
               "WHERE t.id = ?" + ("" if include_deleted else " AND t.deleted_at IS NULL"))
        r = self.conn.execute(sql, (todo_id,)).fetchone()
        return _row(r) if r else None

    def list(self, project_ids=None, inbox=True, state="open", limit=200) -> List[Todo]:
        """project_ids=None means every project. state: open | done | all. Sorted: priority, due, id."""
        where, args = ["t.deleted_at IS NULL"], []
        if project_ids is not None:
            marks = ",".join("?" * len(project_ids)) or "NULL"
            clause = f"t.project_id IN ({marks})" if project_ids else "0"
            where.append(f"({clause}" + (" OR t.project_id IS NULL)" if inbox else ")"))
            args += list(project_ids)
        if state == "open":
            where.append("t.done = 0")
        elif state == "done":
            where.append("t.done = 1")
        order = "t.completed DESC" if state == "done" else "t.priority, t.due IS NULL, t.due, t.id"
        sql = (f"SELECT t.*, p.name AS project_name FROM todos t LEFT JOIN projects p ON p.id = t.project_id "
               f"WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ?")
        return [_row(r) for r in self.conn.execute(sql, args + [limit]).fetchall()]

    def set_done(self, todo_id, done=True):
        self.conn.execute("UPDATE todos SET done = ?, completed = ? WHERE id = ?",
                          (1 if done else 0, _now() if done else None, todo_id))
        self.conn.commit()

    def update(self, todo_id, text=None, priority=None, due=..., project_id=...):
        sets, args = [], []
        if text is not None:
            sets.append("text = ?"), args.append(text)
        if priority is not None:
            sets.append("priority = ?"), args.append(priority)
        if due is not ...:
            sets.append("due = ?"), args.append(due.isoformat() if due else None)
        if project_id is not ...:
            sets.append("project_id = ?"), args.append(project_id)
        if sets:
            self.conn.execute(f"UPDATE todos SET {', '.join(sets)} WHERE id = ?", args + [todo_id])
            self.conn.commit()

    def delete(self, ids):
        stamp = _now()
        self.conn.executemany("UPDATE todos SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
                              [(stamp, i) for i in ids])
        self.conn.commit()
        return stamp

    def restore_last(self):
        """Undo the most recent delete (everything removed in the same 'clear' comes back together)."""
        r = self.conn.execute("SELECT MAX(deleted_at) AS s FROM todos WHERE deleted_at IS NOT NULL").fetchone()
        if not r or not r["s"]:
            return []
        rows = self.conn.execute("SELECT id FROM todos WHERE deleted_at = ?", (r["s"],)).fetchall()
        ids = [x["id"] for x in rows]
        self.conn.execute("UPDATE todos SET deleted_at = NULL WHERE deleted_at = ?", (r["s"],))
        self.conn.commit()
        return [self.get(i) for i in ids]

    def find(self, query, project_ids=None, inbox=True, state="open"):
        """Tasks whose text contains every meaningful word of the query ('the wiring' matches 'wire the wiring harness')."""
        words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in _STOP and len(w) > 1]
        if not words:
            return []
        return [t for t in self.list(project_ids, inbox, state) if all(w in t.text.lower() for w in words)]

    def counts(self, project_ids=None, inbox=True, today=None):
        today = today or date.today()
        items = self.list(project_ids, inbox, "open")
        overdue = sum(1 for t in items if t.due and t.due < today)
        done_today = sum(1 for t in self.list(project_ids, inbox, "done") if (t.completed or "")[:10] == today.isoformat())
        return {"open": len(items), "overdue": overdue, "done_today": done_today}
