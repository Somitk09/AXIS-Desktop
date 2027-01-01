import datetime
import os
from core import parser, executor
import memory
from memory.memory_handler import AXISMemory
from core.executor import *
from internet import handler as web_handler
from mathtools import handler as math_handler
from workspace import handler as workspace_handler
from workspace import todo_handler
from nlu import handler as nlu_handler

commandsList = {}

# define commands
def exit_program(user_input):
    return("Shutting down...")


def list_commands(user_input):
    result = "Avaliable Commands:"
    for command in commandsList:
        result = result + "\n" + (f"- {command}")
    return result

def repeat_message(user_input):
    message = user_input[7:]
    return(message)


def greet_user(user_input):
    name = os.environ.get("AXIS_USER_NAME", "Somit")
    return f"Hello, {name}. What can I do for you?"


def time(user_input):
    now = datetime.datetime.now()
    return(now.strftime("The current time is %I:%M %p"))


def date(user_input):
    today = datetime.date.today()
    return(today.strftime("Today's date is %b %d, %Y"))


def take_note(user_input):
    message = user_input[5:]
    notesList = {}


# list commands in dictionary
commandsList = {
    "exit": exit_program,
    "help": list_commands,
    "repeat": repeat_message,
    "greet": greet_user,
    "time": time,
    "date": date,
    "note": take_note,
    "recall": None,
    "remember": None,
    "forget": None,
    "find": None,
    "keywords": None,
    "open": executor_handler,
    "close": executor_handler,
    "desktop": executor_handler,
    "mute": executor_handler,
    "unmute": executor_handler,
    "volume": executor_handler,
    "increase volume": executor_handler,
    "decrease volume": executor_handler,
    # internet & research
    "search": web_handler.handle_search,
    "summarize": web_handler.handle_summarize,
    "research": web_handler.handle_research,
    # calculator / graphing suite
    "calc": math_handler.handle_calc,
    "solve": math_handler.handle_solve,
    "diff": math_handler.handle_diff,
    "integrate": math_handler.handle_integrate,
    "simplify": math_handler.handle_simplify,
    "graph": math_handler.handle_graph,
    "plot": math_handler.handle_plot,
    "bar": math_handler.handle_bar,
    # projects & files
    "project": workspace_handler.handle_project,
    "new": workspace_handler.handle_new,
    "create": workspace_handler.handle_new,
    "make": workspace_handler.handle_new,
    "locate": workspace_handler.handle_find,
    "todo": todo_handler.handle_todo,
    "todos": todo_handler.handle_todo,
    "task": todo_handler.handle_todo,
    "tasks": todo_handler.handle_todo,
    # natural language
    "nlu": nlu_handler.handle_nlu,
}
