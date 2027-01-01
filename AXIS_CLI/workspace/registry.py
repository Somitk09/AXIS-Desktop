"""Persistent project database (SQLite), stored in the projects folder itself
so it travels with your projects.

Tables: projects, components, activity, meta (active project + number counter).
"""
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from workspace import config, naming, todos
from workspace.config import WorkspaceError

SUBFOLDERS = ("src", "docs", "media")
MAX_NAME = 60


@dataclass
class Project:
    id: int
    number: int
    name: str
    slug: str
    mk: int
    description: str
    hours: float
    created: str
    folder: str  # relative to the projects root

    @property
    def number_str(self):
        return f"{self.number:02d}"

    @property
    def mk_label(self):
        return naming.mk_label(self.mk)

    @property
    def mk_code(self):
        return naming.mk_code(self.mk)

    @property
    def base(self):
        """File base name per the template: name-NN-MKI"""
        return f"{self.slug}-{self.number_str}-{self.mk_code}"


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


class Registry:
    def __init__(self, root=None):
        self.root = config.projects_root() if root is None else root
        self.conn = sqlite3.connect(str(self.root / "projects.db"))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self._init()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.conn.close()

    def _init(self):
        self.conn.executescript("""
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY,
            number INTEGER NOT NULL UNIQUE,
            name TEXT NOT NULL UNIQUE COLLATE NOCASE,
            slug TEXT NOT NULL UNIQUE,
            mk INTEGER NOT NULL DEFAULT 1,
            description TEXT NOT NULL DEFAULT '',
            hours REAL NOT NULL DEFAULT 0,
            created TEXT NOT NULL,
            folder TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS components (
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            name TEXT NOT NULL COLLATE NOCASE,
            UNIQUE (project_id, name)
        );
        CREATE TABLE IF NOT EXISTS activity (
            id INTEGER PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            ts TEXT NOT NULL,
            hours REAL NOT NULL DEFAULT 0,
            note TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
        """)
        self.conn.executescript(todos.SCHEMA)  # existing databases gain the table automatically
        self.conn.commit()

    # ---------------------------------------------------------------- meta
    def _get_meta(self, key):
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def _set_meta(self, key, value):
        if value is None:
            self.conn.execute("DELETE FROM meta WHERE key = ?", (key,))
        else:
            self.conn.execute("REPLACE INTO meta (key, value) VALUES (?, ?)", (key, str(value)))

    # ------------------------------------------------------------ projects
    @staticmethod
    def _row(row):
        return Project(**{k: row[k] for k in row.keys()})

    def create_project(self, name):
        name = " ".join(name.split())
        if not name:
            raise WorkspaceError("what should the project be called?")
        if len(name) > MAX_NAME:
            raise WorkspaceError(f"project names are limited to {MAX_NAME} characters")
        slug = naming.slugify(name)
        if not slug:
            raise WorkspaceError("project names need at least one letter or number")
        clash = self.conn.execute(
            "SELECT name FROM projects WHERE name = ? OR slug = ?", (name, slug)).fetchone()
        if clash:
            raise WorkspaceError(f"a project called '{clash['name']}' already exists")

        # never reuse a number, even after 'project forget' (its folder still exists)
        highest = self.conn.execute("SELECT COALESCE(MAX(number), 0) FROM projects").fetchone()[0]
        number = max(int(self._get_meta("last_number") or 0), highest) + 1
        folder = f"{slug}-{number:02d}"
        try:
            self.conn.execute(
                "INSERT INTO projects (number, name, slug, mk, created, folder) VALUES (?, ?, ?, 1, ?, ?)",
                (number, name, slug, _now(), folder))
            for sub in SUBFOLDERS:
                (self.root / folder / sub).mkdir(parents=True, exist_ok=True)
            self._set_meta("last_number", number)
            self._set_meta("current", slug)
            self.conn.commit()
        except OSError as exc:
            self.conn.rollback()
            raise WorkspaceError(f"couldn't create the project folder ({exc.strerror})")
        project = self.get_by_slug(slug)
        self.log(project, "Project created")
        return project

    def get_by_slug(self, slug):
        row = self.conn.execute("SELECT * FROM projects WHERE slug = ?", (slug,)).fetchone()
        return self._row(row) if row else None

    def get_by_id(self, project_id):
        row = self.conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return self._row(row) if row else None

    def list_projects(self):
        rows = self.conn.execute("SELECT * FROM projects ORDER BY number").fetchall()
        return [self._row(r) for r in rows]

    def current(self):
        slug = self._get_meta("current")
        return self.get_by_slug(slug) if slug else None

    def set_current(self, project):
        self._set_meta("current", project.slug)
        self.conn.commit()

    def resolve(self, ref=None):
        """Find a project by number, name, slug, or unique prefix. No ref -> active project."""
        ref = (ref or "").strip()
        if not ref:
            cur = self.current()
            if cur is None:
                raise WorkspaceError("no active project. Use 'project create <name>' or 'project open <name>'")
            return cur
        projects = self.list_projects()
        if ref.isdigit():
            for p in projects:
                if p.number == int(ref):
                    return p
        slug = naming.slugify(ref)
        for p in projects:
            if p.name.lower() == ref.lower() or p.slug == slug:
                return p
        matches = [p for p in projects if slug and (p.slug.startswith(slug) or slug in p.slug)]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            names = ", ".join(p.name for p in matches)
            raise WorkspaceError(f"'{ref}' matches several projects: {names}")
        raise WorkspaceError(f"no project matches '{ref}'. Try 'project list'")

    def forget(self, project):
        """Remove from the registry only. Files on disk are never touched."""
        self.conn.execute("DELETE FROM projects WHERE id = ?", (project.id,))
        if self._get_meta("current") == project.slug:
            self._set_meta("current", None)
        self.conn.commit()

    def refresh(self, project):
        return self._row(self.conn.execute("SELECT * FROM projects WHERE id = ?", (project.id,)).fetchone())

    # ------------------------------------------------------------- details
    def set_index(self, project, mk):
        self.conn.execute("UPDATE projects SET mk = ? WHERE id = ?", (mk, project.id))
        self.conn.commit()
        project = self.refresh(project)
        self.log(project, f"Index set to {project.mk_label}")
        return project

    def set_description(self, project, text):
        self.conn.execute("UPDATE projects SET description = ? WHERE id = ?", (text.strip(), project.id))
        self.conn.commit()
        return self.refresh(project)

    def add_components(self, project, names):
        added = []
        for name in names:
            name = " ".join(name.split())
            if not name:
                continue
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO components (project_id, name) VALUES (?, ?)", (project.id, name))
            if cur.rowcount:
                added.append(name)
        self.conn.commit()
        if added:
            self.log(project, "Added components: " + ", ".join(added))
        return added

    def remove_component(self, project, name):
        cur = self.conn.execute(
            "DELETE FROM components WHERE project_id = ? AND name = ?", (project.id, " ".join(name.split())))
        self.conn.commit()
        if cur.rowcount:
            self.log(project, f"Removed component: {name}")
        return bool(cur.rowcount)

    def components(self, project):
        rows = self.conn.execute(
            "SELECT name FROM components WHERE project_id = ? ORDER BY rowid", (project.id,)).fetchall()
        return [r["name"] for r in rows]

    # ------------------------------------------------------------ activity
    def log(self, project, note, hours=0.0):
        self.conn.execute(
            "INSERT INTO activity (project_id, ts, hours, note) VALUES (?, ?, ?, ?)",
            (project.id, _now(), hours, note))
        if hours:
            self.conn.execute("UPDATE projects SET hours = hours + ? WHERE id = ?", (hours, project.id))
        self.conn.commit()

    def activity_counts(self, days=84):
        """{'YYYY-MM-DD': number of logged actions} across all projects, for the activity heatmap."""
        since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        rows = self.conn.execute(
            "SELECT substr(ts, 1, 10) AS d, COUNT(*) AS n FROM activity WHERE substr(ts, 1, 10) >= ? GROUP BY d",
            (since,)).fetchall()
        return {r["d"]: r["n"] for r in rows}

    def recent_activity(self, limit=8):
        """Newest entries across all projects: [(ts, project_name, hours, note)]"""
        rows = self.conn.execute(
            "SELECT a.ts, p.name, a.hours, a.note FROM activity a JOIN projects p ON p.id = a.project_id "
            "ORDER BY a.id DESC LIMIT ?", (limit,)).fetchall()
        return [(r["ts"], r["name"], r["hours"], r["note"]) for r in rows]

    def activity(self, project, limit=10):
        rows = self.conn.execute(
            "SELECT ts, hours, note FROM activity WHERE project_id = ? ORDER BY id DESC LIMIT ?",
            (project.id, limit)).fetchall()
        return [(r["ts"], r["hours"], r["note"]) for r in rows]
