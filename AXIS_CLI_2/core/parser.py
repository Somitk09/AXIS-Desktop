# core/parser.py
import os
import re
from core import commands
from core.commands import commandsList
from core.executor import executor_handler
from weather_station import sensors
from memory.memory_handler import input_handler
from mathtools import handler as math_handler
from workspace import handler as workspace_handler
from mathtools import calc as math_calc
from nlu import handler as nlu_handler

UNKNOWN = "Unknown Command. Type 'help' for guidance."

def _dispatch(user_input):
    """Deterministic keyword routing. Returns UNKNOWN if nothing matches. Never calls the NLU."""
    original_input = user_input
    user_input = user_input.lower().strip()

    command_key = user_input.split()[0]  # First word of input
    memory_commands = {
        "recall",
        "remember",
        "forget",
        "find",
        "keywords",
    }


    if original_input.startswith("repeat"):
        return commands.repeat_message(original_input)

    elif user_input.startswith("project"):
        return workspace_handler.handle_project(original_input)

    elif workspace_handler.is_file_search(original_input):  # "find file|folder ..." (plain "find" stays memory)
        return workspace_handler.handle_find(original_input)

    elif user_input.startswith("weather"):
        return sensors.handle_weather(user_input)

    elif command_key in memory_commands:
        return input_handler(original_input)

    elif command_key in commands.commandsList:
        return commandsList[command_key](original_input)


    elif math_handler.looks_like_math(original_input):
        result = math_handler.handle_bare_expression(original_input)
        # "12 times 8" contains words the calculator doesn't know: hand it to the NLU instead
        words = set(re.findall(r"[a-z]{3,}", user_input)) - math_calc.known_names()
        if result.startswith("Math error") and words:
            return UNKNOWN
        return result

    else:
        return UNKNOWN


def handle_input(user_input):
    # 1. an answer to AXIS's last question ("yes", "2", or a command it should learn from)
    reply = nlu_handler.handle_followup(user_input, _dispatch, UNKNOWN)
    if reply is not None:
        return reply

    # 2. natural sentences that start with a built-in command word ("find me my python file")
    if nlu_handler.wants_nlu_first(user_input):
        understood = nlu_handler.interpret_and_run(user_input, _dispatch)
        if understood is not None:
            return understood

    # 3. normal keyword commands, then the NLU as the fallback for everything else
    result = _dispatch(user_input)
    if result == UNKNOWN:
        understood = nlu_handler.interpret_and_run(user_input, _dispatch)
        return understood if understood is not None else UNKNOWN
    return result
