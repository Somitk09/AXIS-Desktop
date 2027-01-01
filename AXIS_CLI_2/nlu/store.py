"""Persistent learning memory (SQLite, local file only; nothing leaves your machine).

  examples    phrases you confirmed or taught, with the intent (and command) they mean
  rejections  phrases where you said 'no, not that' for an intent
"""
import os
import sqlite3
from contextlib import closing
from datetime import datetime

from nlu import text

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".axis_state", "nlu.sqlite3")
MAX_PHRASE = 200


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


class Store:
    def __init__(self, path=None):
        self.path = path or os.environ.get("AXIS_NLU_DB") or DEFAULT_PATH
        with closing(self._conn()) as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS examples (
                id INTEGER PRIMARY KEY,
                phrase TEXT NOT NULL,
                intent TEXT NOT NULL,
                command TEXT,
                count INTEGER NOT NULL DEFAULT 1,
                last_used TEXT NOT NULL,
                UNIQUE (phrase, intent)
            );
            CREATE TABLE IF NOT EXISTS rejections (
                phrase TEXT NOT NULL,
                intent TEXT NOT NULL,
                count INTEGER NOT NULL DEFAULT 1,
                UNIQUE (phrase, intent)
            );
            """)
            conn.commit()

    def _conn(self):
        return sqlite3.connect(self.path)

    @staticmethod
    def _clean(phrase):
        return text.normalize(phrase)[:MAX_PHRASE]

    def add_example(self, phrase, intent, command=None):
        phrase = self._clean(phrase)
        if not phrase:
            return
        with closing(self._conn()) as conn:
            conn.execute(
                "INSERT INTO examples (phrase, intent, command, last_used) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(phrase, intent) DO UPDATE SET count = count + 1, last_used = excluded.last_used, "
                "command = COALESCE(excluded.command, command)", (phrase, intent, command, _now()))
            # a 'yes' cancels an earlier 'no' for the same phrase+intent
            conn.execute("DELETE FROM rejections WHERE phrase = ? AND intent = ?", (phrase, intent))
            conn.commit()

    def add_rejection(self, phrase, intent):
        phrase = self._clean(phrase)
        if not phrase:
            return
        with closing(self._conn()) as conn:
            conn.execute(
                "INSERT INTO rejections (phrase, intent) VALUES (?, ?) "
                "ON CONFLICT(phrase, intent) DO UPDATE SET count = count + 1", (phrase, intent))
            conn.commit()

    def examples(self):
        with closing(self._conn()) as conn:
            return conn.execute("SELECT phrase, intent, command, count FROM examples").fetchall()

    def rejections(self):
        with closing(self._conn()) as conn:
            return conn.execute("SELECT phrase, intent FROM rejections").fetchall()

    def learned(self, limit=15):
        """Newest first, with row ids for 'nlu forget <n>'."""
        with closing(self._conn()) as conn:
            return conn.execute(
                "SELECT id, phrase, intent, count FROM examples ORDER BY last_used DESC, id DESC LIMIT ?",
                (limit,)).fetchall()

    def forget(self, row_id=None):
        with closing(self._conn()) as conn:
            if row_id is None:
                n = conn.execute("SELECT COUNT(*) FROM examples").fetchone()[0]
                m = conn.execute("SELECT COUNT(*) FROM rejections").fetchone()[0]
                conn.execute("DELETE FROM examples")
                conn.execute("DELETE FROM rejections")
                conn.commit()
                return n + m
            row = conn.execute("SELECT phrase, intent FROM examples WHERE id = ?", (row_id,)).fetchone()
            if not row:
                return 0
            conn.execute("DELETE FROM examples WHERE id = ?", (row_id,))
            conn.commit()
            return 1

    def counts(self):
        with closing(self._conn()) as conn:
            return (conn.execute("SELECT COUNT(*) FROM examples").fetchone()[0],
                    conn.execute("SELECT COUNT(*) FROM rejections").fetchone()[0])
