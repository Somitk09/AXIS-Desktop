import datetime, os, sqlite3
from core import commands

class AXISMemory:
    def __init__(self, db_path=None):
        db_path = db_path or os.environ.get("AXIS_MEMORY_DB") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".axis_state", "memory.sqlite3")
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self._create_table()

    def _create_table(self):
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS memory (
            key TEXT PRIMARY KEY,
            value TEXT,
            timestamp TEXT
        )
        """)
        self.conn.commit()

    def store(self, key, value, timestamp):
        self.cursor.execute("REPLACE INTO memory (key, value, timestamp) VALUES (?, ?, ?)", (key, value, timestamp))
        self.conn.commit()
        return f"Saved. {key} is {value}."

    def recall(self, key):
        self.cursor.execute("SELECT value FROM memory WHERE key = ?", (key,))
        result = self.cursor.fetchone()
        if result:
            return f"{key} is " + result[0]
        else:
            return "Memory not found."

    def delete(self, key):
        self.cursor.execute("DELETE FROM memory WHERE key = ?", (key,))
        self.conn.commit()
        return f"Deleted {key}."

    def find(self, query):
        query = f"%{query.lower()}%"
        self.cursor.execute("""
            SELECT key, value, timestamp
            FROM memory
            WHERE LOWER(key) LIKE ? OR LOWER(value) LIKE ?
        """, (query, query))

        results = self.cursor.fetchall()

        if not results:
            return "No matching memories found."

        response = "I found the following memories:\n"
        for key, value, timestamp in results:
            response += f"- {key}: {value} (stored {timestamp})\n"

        return response

    def list(self):
        self.cursor.execute("""
            SELECT key, timestamp
            FROM memory
            ORDER BY key ASC
        """)
        results = self.cursor.fetchall()

        if not results:
            return "No memories stored."

        response = "Stored memories:\n"
        for key, timestamp in results:
            if timestamp:
                response += f"- {key} (stored {timestamp})\n"
            else:
                response += f"- {key}\n"

        return response

    def close(self):
        self.conn.close()

mem = AXISMemory()

def input_handler(user_input):

    if ":" in user_input:
        # Split into key and value
        command = "remember"
        input = user_input[9:]
        key, value = input.split(":", 1)
        key = key.strip().lower()
        value = value.strip()
    elif len(user_input.split()) > 1:
        command, key = user_input.split(" ", 1)
        key = key.strip().lower()
    else:
        command = user_input
        key = None

    timestamp = datetime.datetime.now().isoformat()

    match command:
        case "recall":
            return mem.recall(key)
        case "remember":
            return mem.store(key, value, timestamp)
        case "forget":
            return mem.delete(key)
        case "find":
            return mem.find(key)
        case "keywords":
            return mem.list()
        case _:
            return "Command not found. Try again."
