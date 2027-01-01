from core import parser, commands

def verify_automation(name,requests):
    steps = requests.split(" > ")
    for step in steps:
        command = step.split()[0]
        if command not in commands.commandsList:
            return False
        else:
            return True

def run_automation(name):
    steps = protocols[name]
    for step in steps:
        parser.handle_input(step)

import datetime, sqlite3
from core import commands

class AXISProtocols:
    def __init__(self, db_path ="/Users/somit/IdeaProjects/AXIS_CLI/protocols.db"):
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self._create_table()

    def _create_table(self):
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS protocols (
            protocol TEXT PRIMARY KEY,
            requests TEXT,
        )
        """)
        self.conn.commit()

    def store(self, protocol, requests):
        if "not valid." in verify_automation(protocol, requests):
            return verify_automation(protocol, requests)
        else:
            self.cursor.execute("REPLACE INTO protocols (protocol, requests) VALUES (?, ?)", (protocol, requests))
            self.conn.commit()
            return f"Saved. {protocol} Protocol is saved as {requests}."

    def recall(self, name):
        self.cursor.execute("SELECT value FROM protocols WHERE key = ?", (name,))
        result = self.cursor.fetchone()
        if result:
            return f"{name} is " + result[0]
        else:
            return "Protocol not found."

    def delete(self, name):
        self.cursor.execute("DELETE FROM protocol WHERE key = ?", (name,))
        self.conn.commit()
        return f"Deleted {name} Protocol."

    def find(self, query):
        query = f"%{query.lower()}%"
        self.cursor.execute("""
                            SELECT key, value, timestamp
                            FROM protocols
                            WHERE LOWER(protocol) LIKE ? OR LOWER(requests) LIKE ?
                            """, (query, query))
        results = self.cursor.fetchall()
        if not results:
            return "No matching protocols found."
        response = "I found the following protocols:\n"
        for protocol, requests in results:
            response += f"- {protocol}: {requests}\n"
        return response

    def list(self):
        self.cursor.execute("""
                            SELECT key, timestamp
                            FROM memory
                            ORDER BY key ASC
                            """)
        results = self.cursor.fetchall()
        if not results:
            return "No protocols defined."
        response = "Defined protocols:\n"
        for protocol in results:
            response += f"- {protocol} \n"
        return response

    def close(self):
        self.conn.close()

proto = AXISProtocols()

def input_handler(user_input):

    if ":" in user_input:
        # Split into key and value
        command = "set"
        input = user_input[4:]
        name, steps = input.split(":", 1)
        name = name.strip().lower()
        steps = steps.strip()
    elif len(user_input.split()) > 1:
        command, name = user_input.split(" ", 1)
        name = name.strip().lower()

    else:
        command = user_input
        name = None

    match command:
        case "define":
            return proto.recall(name)
        case "set":
            return proto.store(name, steps)
        case "delete":
            return proto.delete(name)
        case "find":
            return proto.find(name)
        case "keywords":
            return proto.list()
        case _:
            return "Command not found. Try again."
