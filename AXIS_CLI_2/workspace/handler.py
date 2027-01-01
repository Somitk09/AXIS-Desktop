"""Command entry points: `project ...`, `new/create/make ...`, `find file|folder ...`, `locate ...`.
Each takes the raw user input (original capitalization preserved)."""
import re
from datetime import datetime
from pathlib import Path

from workspace import config, creator, finder, naming
from workspace.config import WorkspaceError
from workspace.registry import Registry

PROJECT_USAGE = """Project commands:
  project create <name>        start a new project (becomes the active project)
  project list                 list all projects
  project open <name|number>   make a project active
  project show [name]          details, components, recent activity
  project log [2h] <note>      record work (and optionally hours)
  project add <component>      add components (comma-separated)
  project remove <component>   remove a component
  project index <MK II>        change the project's index
  project describe <text>      set the project's objective
  project folder               open the project folder
  project forget <name>        unregister a project (files are NOT deleted)"""

NEW_USAGE = """Create things in the active project:
  new py|md|txt|pdf|docx|ino [label]    e.g. new py servo_test
  new folder <name>                     e.g. new folder images
  new <name>.<ext>                      e.g. new utils.py
  add 'in <project>' to target another project.  Also works: 'make me a python file called utils'"""

# words that describe the file type again ("python script", "arduino sketch"), not its name
TYPE_NOISE = {"script", "sketch", "program", "code", "source", "document", "doc"}
FOLDER_WORDS = {"folder", "folders", "directory", "dir", "dirs", "directories"}
FILLERS = {"me", "a", "an", "the", "new", "some", "called", "named", "please", "for", "my", "file",
           "document", "empty"}
TYPE_ALIASES = {
    "python": "py", "py": "py", "markdown": "md", "md": "md", "text": "txt", "txt": "txt",
    "pdf": "pdf", "word": "docx", "doc": "docx", "docx": "docx", "arduino": "ino", "ino": "ino",
    "sketch": "ino", "javascript": "js", "js": "js", "html": "html", "css": "css", "json": "json",
    "csv": "csv", "shell": "sh", "bash": "sh", "sh": "sh", "cpp": "cpp", "c++": "cpp", "c": "c",
    "obj": "obj", "stl": "stl", "svg": "svg", "yaml": "yaml", "gcode": "gcode",
}
FIND_KIND_WORDS = {"file": "file", "files": "file", "folder": "folder", "folders": "folder",
                   "dir": "folder", "dirs": "folder", "directory": "folder", "directories": "folder"}
FIND_FILLERS = {"named", "called", "for", "the", "a", "my", "me", "an"}


def _error(exc):
    return f"Project error: {exc}"


def _split_in_project(reg, tokens):
    """'... in <project>' -> (tokens_without_suffix, project or None). Only if it really is a project."""
    lowered = [t.lower() for t in tokens]
    if "in" in lowered:
        i = len(lowered) - 1 - lowered[::-1].index("in")
        ref = " ".join(tokens[i + 1:])
        if i > 0 and ref:
            try:
                return tokens[:i], reg.resolve(ref)
            except WorkspaceError:
                pass
    return tokens, None


# ------------------------------------------------------------------ project
def handle_project(raw):
    parts = raw.strip().split(None, 2)
    if len(parts) < 2:
        return PROJECT_USAGE
    sub = parts[1].lower()
    rest = parts[2].strip() if len(parts) > 2 else ""
    try:
        with Registry() as reg:
            return _project_command(reg, sub, rest)
    except WorkspaceError as exc:
        return _error(exc)
    except OSError as exc:
        return _error(f"file system problem ({exc.strerror})")


def _fmt_hours(h):
    return f"{h:g} hour" + ("" if h == 1 else "s")


def _project_command(reg, sub, rest):
    root = reg.root
    if sub in ("create", "new"):
        p = reg.create_project(rest)
        return (f"Created project {p.number_str} '{p.name}' ({p.mk_label}) at "
                f"{config.display_path(root / p.folder)} and made it the active project.\n"
                f"Files will be named {p.base}.<ext>. Try: new py, new pdf, new folder <name>")
    if sub == "list":
        projects = reg.list_projects()
        if not projects:
            return "No projects yet. Start one with: project create <name>"
        cur = reg.current()
        lines = [f"Projects in {config.display_path(root)}:"]
        for p in projects:
            mark = "*" if cur and cur.id == p.id else " "
            lines.append(f"{mark} {p.number_str}  {p.name}  ({p.mk_label}, {_fmt_hours(p.hours)})")
        lines.append("(* = active)")
        return "\n".join(lines)
    if sub in ("open", "switch", "use"):
        p = reg.resolve(rest or None) if rest else _need(rest, "which project?")
        reg.set_current(p)
        return f"Active project: {p.number_str} {p.name} ({p.mk_label})."
    if sub in ("show", "info"):
        return _show(reg, reg.resolve(rest or None))
    if sub == "log":
        return _log(reg, reg.resolve(), rest)
    if sub == "add":
        p = reg.resolve()
        names = [n for n in (x.strip() for x in rest.split(",")) if n]
        if not names:
            return "Usage: project add <component>[, <component>...]"
        added = reg.add_components(p, names)
        if not added:
            return "Those components are already listed."
        return f"Added to {p.name}: {', '.join(added)}."
    if sub in ("remove", "rm"):
        p = reg.resolve()
        if not rest:
            return "Usage: project remove <component>"
        return (f"Removed {rest} from {p.name}." if reg.remove_component(p, rest)
                else f"{p.name} has no component called '{rest}'.")
    if sub == "index":
        p = reg.resolve()
        if not rest:
            return f"{p.name} is at {p.mk_label}. Change it with: project index MK II"
        p = reg.set_index(p, naming.parse_index(rest))
        return f"{p.name} is now {p.mk_label}. New files will be named {p.base}.<ext>."
    if sub in ("describe", "description"):
        p = reg.resolve()
        if not rest:
            return "Usage: project describe <text>"
        reg.set_description(p, rest)
        return f"Objective saved for {p.name}."
    if sub == "folder":
        p = reg.resolve(rest or None)
        path = root / p.folder
        opened = config.open_path(path)
        return f"{config.display_path(path)}" + (" (opened)" if opened else "")
    if sub == "forget":
        if not rest:
            return "Usage: project forget <name>"
        p = reg.resolve(rest)
        reg.forget(p)
        return (f"Unregistered '{p.name}'. Its files in {config.display_path(root / p.folder)} "
                "were not deleted.")
    return PROJECT_USAGE


def _need(_rest, message):
    raise WorkspaceError(message)


def _show(reg, p):
    folder = reg.root / p.folder
    files = [f for f in folder.rglob("*") if f.is_file()] if folder.exists() else []
    comps = reg.components(p)
    lines = [
        f"Project {p.number_str}: {p.name} ({p.mk_label})",
        f"  Folder:      {config.display_path(folder)}",
        f"  Time worked: {_fmt_hours(p.hours)}",
        f"  Created:     {p.created}",
        f"  Components:  {', '.join(comps) if comps else 'none yet'}",
        f"  Objective:   {p.description or 'not set'}",
        f"  Files:       {len(files)}",
    ]
    activity = reg.activity(p, 5)
    if activity:
        lines.append("  Recent activity:")
        for ts, hrs, note in activity:
            lines.append(f"    {ts}  {('+' + format(hrs, 'g') + 'h') if hrs else '    '}  {note}")
    return "\n".join(lines)


_DURATION = re.compile(r"^(\d+(?:\.\d+)?)\s*(h|hr|hrs|hour|hours|m|min|mins|minute|minutes)\b[\s:,-]*(.*)$",
                       re.IGNORECASE)


def _log(reg, p, rest):
    if not rest:
        return "Usage: project log [2h|45m] <note>   e.g. project log 1.5h wired the servo"
    hours, note = 0.0, rest
    m = _DURATION.match(rest)
    if m:
        amount, unit, note = float(m.group(1)), m.group(2).lower(), m.group(3).strip()
        hours = amount / 60 if unit.startswith("m") else amount
        if not 0 < hours <= 24:
            raise WorkspaceError("a single entry must be between 0 and 24 hours")
        note = note or "Work session"
    reg.log(p, note, hours)
    p = reg.refresh(p)
    extra = f" (+{hours:.2g}h, total {_fmt_hours(p.hours)})" if hours else ""
    return f"Logged to {p.name}{extra}: {note}"


# ---------------------------------------------------------------------- new
def parse_new(raw):
    """-> ('project', name) | ('folder', label) | (ext, label_or_None). Raises WorkspaceError."""
    tokens = [t for t in raw.split()[1:] if t.lower() not in FILLERS]
    if not tokens:
        raise WorkspaceError("what should I create?\n" + NEW_USAGE)
    first = tokens[0].lower()
    rest = tokens[1:]
    if first == "project":
        return "project", " ".join(rest)
    if first in FOLDER_WORDS:
        return "folder", " ".join(rest)
    if first in TYPE_ALIASES:
        while rest and rest[0].lower() in TYPE_NOISE:
            rest = rest[1:]
        label = " ".join(rest)
        if label.lower() in ("project", "this project", "current project", "the project"):
            label = ""
        return TYPE_ALIASES[first], label or None
    m = re.fullmatch(r"(.+)\.([A-Za-z0-9]{1,6})", tokens[0])
    if m:  # new utils.py
        label = " ".join([m.group(1)] + rest)
        return m.group(2).lower(), label
    raise WorkspaceError(f"I don't know how to create '{tokens[0]}'.\n" + NEW_USAGE)


def handle_new(raw):
    try:
        with Registry() as reg:
            tokens = raw.split()
            # peel off an optional 'in <project>' before parsing the rest
            body, target = _split_in_project(reg, tokens[1:])
            kind, label = parse_new(" ".join([tokens[0]] + body))
            if kind == "project":
                return _project_command(reg, "create", label)
            project = target or reg.resolve()
            if kind == "folder":
                if not label:
                    raise WorkspaceError("what should the folder be called?")
                path = creator.create_folder(reg, project, label)
                return (f"Created folder {path.relative_to(reg.root / project.folder).as_posix()}/ "
                        f"in {project.name} ({config.display_path(path)}).")
            path = creator.create_file(reg, project, kind, label)
            rel = path.relative_to(reg.root / project.folder).as_posix()
            return (f"Created {path.name} in {project.name}/{Path(rel).parent.as_posix()} "
                    f"({project.mk_label}).\n{config.display_path(path)}")
    except WorkspaceError as exc:
        return _error(exc)
    except OSError as exc:
        return _error(f"file system problem ({exc.strerror})")


# --------------------------------------------------------------------- find
def is_file_search(raw):
    parts = raw.split()
    return len(parts) > 1 and parts[0].lower() == "find" and parts[1].lower() in FIND_KIND_WORDS


def handle_find(raw):
    tokens = raw.split()[1:]
    kind = "any"
    if tokens and tokens[0].lower() in FIND_KIND_WORDS:
        kind, tokens = FIND_KIND_WORDS[tokens[0].lower()], tokens[1:]
    tokens = [t for t in tokens if t.lower() not in FIND_FILLERS]
    anywhere = bool(tokens) and tokens[-1].lower() in ("anywhere", "everywhere")
    if anywhere:
        tokens = tokens[:-1]
    try:
        with Registry() as reg:
            scope_project = None
            if not anywhere:
                tokens, scope_project = _split_in_project(reg, tokens)
            query = " ".join(tokens).strip()
            if not query:
                return "Usage: find file|folder <name> [in <project>]   (add 'anywhere' to search your whole home folder)"
            if anywhere:
                base, label, limit = Path.home(), "your home folder", 8
            elif scope_project:
                base, label, limit = reg.root / scope_project.folder, scope_project.name, None
            else:
                base, label, limit = reg.root, "your projects", None
            matches, total, timed_out = finder.search(query, base, kind, time_limit=limit)
            return _format_matches(query, matches, total, timed_out, base, label, anywhere)
    except WorkspaceError as exc:
        return _error(exc)


def _format_matches(query, matches, total, timed_out, base, label, anywhere):
    if not matches:
        note = " (search stopped early, try a more specific name)" if timed_out else ""
        hint = "" if anywhere else " Add 'anywhere' to search your whole home folder."
        return f"Nothing in {label} matches '{query}'.{note}{hint}"
    lines = [f"Found {total} match{'es' if total != 1 else ''} for '{query}' in {label}:"]
    for i, m in enumerate(matches, 1):
        try:
            rel = m.path.relative_to(base).as_posix()
        except ValueError:
            rel = str(m.path)
        shown = f"~/{rel}" if anywhere else rel
        when = datetime.fromtimestamp(m.mtime).strftime("%Y-%m-%d")
        detail = when if m.is_dir else f"{finder.human_size(m.size)}, {when}"
        lines.append(f"{i}. [{'folder' if m.is_dir else 'file'}] {shown}{'/' if m.is_dir else ''}  ({detail})")
    if total > len(matches):
        lines.append(f"...and {total - len(matches)} more. Be more specific to narrow it down.")
    if timed_out:
        lines.append("(search stopped early after a time limit; results may be incomplete)")
    return "\n".join(lines)
