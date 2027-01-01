"""Intent catalogue: what AXIS can understand, how to extract details ("slots"), and
which ordinary AXIS command each intent becomes.

Adding a capability = add an Intent with a few seed phrases and a builder. The
builder returns a Built(command) or Built(missing="question to ask the user").
The NLU never executes anything itself: it only produces a command string for the
existing parser.
"""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from nlu import mathwords
from workspace.handler import TYPE_ALIASES


@dataclass
class Built:
    command: Optional[str] = None
    missing: Optional[str] = None


@dataclass
class Intent:
    name: str
    desc: str
    seeds: List[str]
    build: Callable[[str], Built]
    risky: bool = False  # always confirm first, however confident


# ------------------------------------------------------------------ helpers
def _words(raw):
    return [w for w in re.split(r"\s+", raw.strip()) if w]


def _bare(word):
    w = re.sub(r"^[^\w+#]+|[^\w+#]+$", "", word).lower()
    return re.sub(r"['\u2019](?:d|ll|m|s|re|ve|t)$", "", w)  # i'd -> i, let's -> let, what's -> what


def _called(raw):
    m = re.search(r"\b(?:called|named|titled|name it|call it)\s+[\"']?(.+?)[\"']?[.!?]*\s*$", raw, re.IGNORECASE)
    return m.group(1).strip() if m else None


def _strip_edges(raw, noise):
    """Trim noise words from both ends only, so 'how to wire a servo' keeps its inner 'to'."""
    words = _words(raw)
    while words and _bare(words[0]) in noise:
        words.pop(0)
    while words and _bare(words[-1]) in noise:
        words.pop()
    return " ".join(w.strip("?!.,") if i == len(words) - 1 else w for i, w in enumerate(words)).strip()


def _drop_noise(raw, noise):
    return " ".join(w.strip("?!.,") for w in _words(raw) if _bare(w) not in noise).strip()


def _project_suffix(raw):
    """'... in the lamp project' -> (text_without_suffix, 'lamp')"""
    m = re.search(r"\b(?:in|inside|within|from)\s+(?:the\s+|my\s+)?(.+?)(?:\s+project)?\s*[?.!]*$", raw, re.IGNORECASE)
    if not m or not m.group(1).strip():
        return raw, None
    return raw[:m.start()].strip(), m.group(1).strip()


def _project_names():
    """Registered project names (empty if you haven't created any, and never creates files)."""
    root = Path(os.environ.get("AXIS_PROJECTS_DIR") or "~/AXIS_Projects").expanduser()
    if not (root / "projects.db").exists():
        return []
    try:
        from workspace.registry import Registry
        with Registry(root) as reg:
            return [p.name for p in reg.list_projects()]
    except Exception:
        return []


def _known_project(raw, skip=frozenset()):
    """Match the sentence against your real project names: 'the lamp project' -> 'Smart Lamp'.
    Returns None when nothing matches or when two projects match equally (ambiguous)."""
    from nlu.text import STOPWORDS
    spoken = set(re.findall(r"[a-z0-9]+", raw.lower()))
    scored = []
    for name in _project_names():
        words = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if len(w) >= 3 and w not in skip
                 and w not in STOPWORDS and w != "project"]
        hits = sum(1 for w in words if w in spoken)
        if hits:
            scored.append((hits, name))
    if not scored:
        return None
    scored.sort(reverse=True)
    if len(scored) > 1 and scored[0][0] == scored[1][0]:
        return None
    return scored[0][1]


# ----------------------------------------------------------------- builders
_PROJECT_NOISE = {"start", "starting", "set", "setup", "up", "create", "make", "new", "a", "an", "the", "my",
                  "project", "for", "me", "i", "want", "to", "begin", "kick", "off", "please", "can", "you",
                  "would", "like", "need", "let", "us", "lets", "build", "working", "work", "on", "another",
                  "fresh", "go", "spin", "initialize", "idea", "id"}


def b_create_project(raw):
    name = _called(raw) or _drop_noise(raw, _PROJECT_NOISE)
    return Built(f"project create {name}") if name else Built(missing="What should the project be called?")


def _find_ext(raw):
    for w in _words(raw):
        b = _bare(w)
        if b in TYPE_ALIASES:
            return TYPE_ALIASES[b], None
        m = re.fullmatch(r"(.+)\.([a-z0-9]{1,6})", b)
        if m and m.group(2) in TYPE_ALIASES.values():
            return m.group(2), m.group(1)
    return None, None


def b_new_file(raw):
    ext, dotted_label = _find_ext(raw)
    if not ext:
        return Built(missing="What kind of file? (python, markdown, text, pdf, word, arduino...)")
    label = _called(raw) or dotted_label
    return Built(f"new {ext} {label or ''}".strip())


def b_new_folder(raw):
    label = _called(raw)
    if not label:
        m = re.search(r"\b(?:folder|directory|dir)\s+(?:for|called|named)?\s*(?:the\s+|my\s+)?(.+?)[.!?]*\s*$", raw, re.IGNORECASE)
        label = m.group(1).strip() if m else None
    return Built(f"new folder {label}") if label else Built(missing="What should the folder be called?")


_FIND_NOISE = {"where", "is", "are", "was", "my", "the", "a", "an", "find", "locate", "look", "looking", "for", "file",
               "files", "folder", "folders", "directory", "directories", "dir", "i", "saved", "made", "created",
               "put", "left", "last", "that", "those", "called", "named", "about", "me", "can", "you", "please",
               "show", "get", "pull", "up", "somewhere", "did", "do", "cant", "can't", "with", "in", "name", "has",
               "have", "it", "this", "yesterday", "wrote", "make", "need", "want", "to", "search", "projects",
               "document", "documents", "s", "s", "all", "any", "of", "on", "from", "wheres", "hey", "know"}
_EVERYWHERE = {"anywhere", "everywhere", "computer", "laptop", "mac", "machine", "whole", "entire", "system", "disk"}


def b_find_file(raw):
    bare = {_bare(w) for w in _words(raw)}
    kind = "folder" if bare & {"folder", "folders", "directory", "directories", "dir"} else "file"
    if not bare & {"file", "files", "document", "documents", "pdf", "python", "markdown", "docx", "sketch"} and kind == "file":
        kind = "any"
    body, project = _project_suffix(raw)
    query = _called(body) or _drop_noise(body, _FIND_NOISE | _EVERYWHERE | set(TYPE_ALIASES))
    if not _called(body):  # "my python file" / "the pdf about the lamp": the type narrows the search too
        exts = [TYPE_ALIASES[b] for b in bare if b in TYPE_ALIASES]
        if exts:
            query = f"{query} {exts[0]}".strip()
    if not query:
        return Built(missing="What should I look for?")
    suffix = ""
    if bare & _EVERYWHERE:
        suffix = " anywhere"
    elif project:
        suffix = f" in {project}"
    verb = f"find {kind}" if kind != "any" else "locate"
    return Built(f"{verb} {query}{suffix}")


def b_list_projects(raw):
    return Built("project list")


_SHOW_NOISE = {"tell", "me", "about", "the", "project", "projects", "status", "details", "info", "information",
               "show", "what", "is", "how", "going", "with", "on", "my", "current", "this", "overview", "summary",
               "give", "a", "whats", "s", "in", "of", "please", "currents", "doing", "detail"}


def b_show_project(raw):
    name = _known_project(raw, _SHOW_NOISE) or _drop_noise(raw, _SHOW_NOISE)
    return Built(f"project show {name}".strip())


_OPEN_PROJECT_NOISE = {"switch", "to", "the", "project", "let", "us", "lets", "work", "working", "on", "open",
                       "activate", "make", "active", "go", "back", "my", "focus", "change", "use", "pick", "select",
                       "start", "i", "want", "set", "current", "please", "now", "s", "as", "again", "can", "you"}


def b_open_project(raw):
    name = _known_project(raw, _OPEN_PROJECT_NOISE) or _drop_noise(raw, _OPEN_PROJECT_NOISE)
    return Built(f"project open {name}") if name else Built(missing="Which project?")


_DURATION = re.compile(r"\b(\d+(?:\.\d+)?|an|a|half an?)\s*(hours?|hrs?|h|minutes?|mins?|m)\b", re.IGNORECASE)


def b_log_work(raw):
    spoken = mathwords.words_to_digits(raw)  # "forty five minutes" -> "45 minutes"
    m = _DURATION.search(spoken)
    dur, rest = "", spoken
    if m:
        amount = m.group(1).lower()
        value = {"an": "1", "a": "1", "half an": "0.5", "half a": "0.5"}.get(amount, amount)
        unit = "m" if m.group(2).lower().startswith("m") else "h"
        dur = f"{value}{unit}"
        rest = spoken[m.end():]
    elif re.search(r"\b(?:hours?|hrs?|minutes?|mins?)\b", spoken, re.IGNORECASE):
        # a time unit is there but no amount we understand: don't log a half-empty record
        return Built(missing="I couldn't tell how long that was. Try: 45 minutes, or 2 hours.")
    note_m = re.search(r"\b(?:on|for|doing|about|working on|of)\s+(.+?)[.!?]*\s*$", rest, re.IGNORECASE)
    if note_m:
        note = note_m.group(1).strip()
    else:  # "I spent an hour soldering": whatever follows the duration is the note
        note = _strip_edges(rest, {"of", "on", "for", "doing", "about", "working", "today", "yesterday", "just",
                                   "now", "earlier", "spent", "i", "did", "the", "that", "to", "project"})
    note = re.sub(r"\b(today|yesterday|just now|earlier)\b", "", note, flags=re.IGNORECASE).strip()
    if not dur and not note:
        return Built(missing="How long did you work, and on what? (e.g. 2 hours on the servo wiring)")
    return Built(" ".join(part for part in ("project log", dur, note) if part))


_COMP_NOISE = {"add", "an", "a", "the", "to", "my", "components", "component", "parts", "part", "list", "project",
               "also", "uses", "using", "use", "need", "needs", "include", "includes", "put", "in", "of", "its",
               "our", "i", "we", "it", "has", "have", "with", "into", "this", "build", "bill", "materials", "bom",
               "record", "that", "please", "track", "and", "since", "s", "now"}


def b_add_component(raw):
    parts = re.split(r"\s*(?:,|&|\band\b)\s*", raw)
    items = []
    for p in parts:
        cleaned = _strip_edges(p, _COMP_NOISE)
        if cleaned:
            items.append(cleaned)
    return Built("project add " + ", ".join(items)) if items else Built(missing="Which component should I add?")


_SEARCH_NOISE = {"please", "can", "could", "would", "you", "me", "the", "web", "internet", "online", "look", "looking",
                 "up", "lookup", "search", "google", "browse", "find", "out", "for", "about", "some", "info",
                 "information", "hey", "i", "want", "to", "need", "like", "what", "does", "say", "on", "a", "an",
                 "something", "anything", "do", "s", "is", "there", "learn", "tell"}


def b_web_search(raw):
    q = _strip_edges(raw, _SEARCH_NOISE)
    return Built(f"search {q}") if q else Built(missing="What should I search for?")


_RESEARCH_NOISE = {"research", "please", "can", "you", "could", "write", "me", "a", "an", "report", "on", "about",
                   "into", "and", "save", "it", "them", "compile", "sources", "source", "notes", "keep", "document",
                   "everything", "i", "want", "to", "learn", "need", "find", "out", "look", "dig", "give", "summary",
                   "of", "the", "for", "some", "deep", "dive", "gather", "make", "do", "findings", "summarize",
                   "with", "all", "files", "file", "my", "then", "up", "s", "that", "these", "those"}


def b_research(raw):
    topic = _strip_edges(raw, _RESEARCH_NOISE)
    return Built(f"research {topic}") if topic else Built(missing="What should I research?")


def b_summarize_url(raw):
    m = re.search(r"https?://\S+", raw)
    if not m:
        return Built(missing="Which link? Paste the full URL (starting with http).")
    return Built(f"summarize {m.group(0).rstrip('.,)')}")


def b_calc(raw):
    expr = mathwords.to_expression(raw)
    if not any(c.isdigit() for c in expr):
        return Built(missing="What should I calculate?")
    return Built(f"calc {expr}")


def b_solve(raw):
    expr = mathwords.to_expression(raw)
    return Built(f"solve {expr}") if expr else Built(missing="Which equation should I solve?")


def b_graph(raw):
    body, rng = mathwords.extract_range(raw)
    expr = mathwords.to_expression(body)
    if not expr:
        return Built(missing="What should I graph? (e.g. sine of x, or x squared)")
    expr = re.sub(r"^y\s*=\s*", "", expr)
    return Built(f"graph {expr}" + (f" from {rng[0]} to {rng[1]}" if rng else ""))


_APP_NOISE = {"open", "launch", "start", "run", "fire", "up", "the", "app", "application", "program", "please",
              "can", "you", "could", "for", "me", "i", "want", "to", "need", "use", "pull", "bring", "close", "quit",
              "kill", "stop", "shut", "down", "out", "of", "exit", "would", "like", "s"}


def b_open_app(raw):
    name = _drop_noise(raw, _APP_NOISE)
    return Built(f"open {name}") if name else Built(missing="Which app?")


def b_close_app(raw):
    name = _drop_noise(raw, _APP_NOISE)
    return Built(f"close {name}") if name else Built(missing="Which app?")


_TODO_NOUN = r"(?:to-?do|todo|task)s?(?:\s+list)?"
_ADD_PATTERNS = (
    r"\b(?:add|put|stick|throw|jot down|write down|note|log)\s+(.+?)\s+(?:to|on|onto|into|in)\s+(?:my |the |our )?" + _TODO_NOUN + r"\b",
    r"\b(?:i need to remember to|i have to remember to|i need to remind myself to|remind me to|remind me about|"
    r"need to remember to|remember to|don'?t forget to|do not forget to|don'?t let me forget to|"
    r"i need to|i have to|i should|i must|i gotta|i'?ve got to|note to self(?:,|:)?(?: to)?)\s+(.+)$",
    r"^" + _TODO_NOUN + r"\s*[:\-]\s*(.+)$",
    r"\b(?:add|create|new|make)\s+(?:a\s+|an\s+)?(?:to-?do|todo|task)(?:\s+(?:to|for|called|named|:))?\s*(.+)$",
)


def b_add_todo(raw):
    s = raw.strip().rstrip(".!?")
    for pattern in _ADD_PATTERNS:
        m = re.search(pattern, s, re.IGNORECASE)
        if m and m.group(1).strip():
            return Built(f"todo add {m.group(1).strip()}")
    return Built(missing="What should I add to your to-do list?")


def b_list_todos(raw):
    low = raw.lower()
    scope = ""
    if re.search(r"\b(overdue|late|behind|past due)\b", low):
        scope = " overdue"
    elif re.search(r"\btoday\b", low):
        scope = " today"
    elif re.search(r"\b(this week|coming up|upcoming|next few days)\b", low):
        scope = " week"
    elif re.search(r"\b(finished|completed|done)\b", low):
        scope = " done"
    return Built("todo list" + (" all" if re.search(r"\b(all|every|everything)\b", low) else "") + scope)


_DONE_PATTERNS = (
    r"\b(?:mark|tick|check|cross|strike)\s+(?:off\s+)?(.+?)(?:\s+(?:as\s+)?(?:done|complete|completed|finished|off))?"
    r"(?:\s+(?:on|in|from)\s+(?:my |the )?" + _TODO_NOUN + r")?$",
    r"\b(?:finished|completed|done with|finished with|did)\s+(.+)$",
    r"^(.+?)\s+(?:is|are)\s+(?:now\s+)?(?:done|complete|completed|finished)$",
)


def b_complete_todo(raw):
    s = raw.strip().rstrip(".!?")
    num = re.search(r"\b(?:task|todo|item|number|no\.?|#)\s*#?(\d+)\b|#(\d+)", s, re.IGNORECASE)
    if num:
        return Built(f"todo done {num.group(1) or num.group(2)}")
    for pattern in _DONE_PATTERNS:
        m = re.search(pattern, s, re.IGNORECASE)
        if m and m.group(1).strip():
            return Built(f"todo done {m.group(1).strip()}")
    return Built(missing="Which task is done? (a number from 'todo', or a few words from it)")


def _static(command):
    return lambda raw: Built(command)


# ---------------------------------------------------------------- catalogue
INTENTS = [
    Intent("create_project", "start a new project", [
        "start a new project called lamp", "set up a project for my robot arm", "I want to begin a new project",
        "create a project named multitool", "new project smart lamp", "kick off a project for the weather station",
        "can you make me a new project", "let's start working on a new idea called drone",
        "I'd like to start a fresh project", "spin up a project for my thesis"], b_create_project),
    Intent("new_file", "create a file in the active project", [
        "make me a python file called utils", "I need a pdf for this project", "create a word document",
        "generate a markdown file for my notes", "give me a new text file", "start a python script named servo test",
        "can you set up an arduino sketch", "I want a pdf project sheet", "make a docx called report",
        "create a json file", "new html page called index", "write me a blank python script"], b_new_file),
    Intent("new_folder", "create a folder in the active project", [
        "make a folder called images", "create a new directory for the cad files", "I need a folder named raw data",
        "add a folder for photos", "new folder called docs backup", "set up a directory named firmware",
        "can you create a folder for screenshots"], b_new_folder),
    Intent("find_file", "find a file or folder", [
        "where is my servo file", "find the pdf about the lamp", "look for a folder called images",
        "locate the python file I made yesterday", "I can't find my design notes", "where did I save the wiring diagram",
        "search my projects for the esp32 sketch", "show me files with servo in the name",
        "find that document I wrote", "where's the folder with the cad models"], b_find_file),
    Intent("list_projects", "list your projects", [
        "what projects do I have", "show me my projects", "list all projects", "which projects am I working on",
        "give me a list of my projects", "what am I currently building", "show all my projects"], b_list_projects),
    Intent("show_project", "show a project's details", [
        "tell me about the lamp project", "how is the multitool project going", "show me the status of this project",
        "give me details on the smart lamp", "what's the current project's info", "project summary please",
        "what's in the weather station project"], b_show_project),
    Intent("open_project", "switch the active project", [
        "switch to the multitool project", "let's work on the lamp", "make lamp the active project",
        "go back to the weather station project", "I want to work on the drone project now",
        "change the active project to multitool", "use the lamp project", "set the current project to thesis"],
        b_open_project),
    Intent("log_work", "log work time on the project", [
        "log 2 hours on the servo wiring", "I worked for 45 minutes on the mount", "add 3 hours to the project",
        "record that I spent an hour soldering", "track 90 minutes of debugging", "note that I did 2 hours of testing",
        "I put in 4 hours on the firmware today", "log 30 minutes for calibration"], b_log_work),
    Intent("add_component", "add components to the project", [
        "add an esp32 to the components", "the project uses a servo motor and a raspberry pi",
        "include a mechanical switch in the parts list", "I need to add an led strip to my components",
        "add a 5v relay and a buzzer to the component list", "put a temperature sensor in the project parts",
        "this build also uses a breadboard"], b_add_component),
    Intent("web_search", "search the web", [
        "look up esp32 deep sleep current", "google how to wire a servo", "search the web for micropython pwm",
        "what does the internet say about lidar", "find information online about stepper drivers",
        "can you search for raspberry pi gpio pinout", "browse for arduino interrupt examples",
        "look online for the best 3d printer filament"], b_web_search),
    Intent("research", "research a topic and save a report", [
        "research esp32 deep sleep and save it", "write me a report on servo motors",
        "dig into lidar sensors and compile sources", "I want to learn about mqtt and keep notes",
        "do a deep dive on home assistant and save the findings", "compile research on battery chemistry",
        "make a research document about stepper motors", "gather sources about pid control and summarize them"],
        b_research),
    Intent("summarize_url", "summarize a web page", [
        "summarize this page https://example.com/article", "give me the gist of this article",
        "tl;dr this link", "can you sum up this webpage for me", "what does this url say",
        "read this link and summarize it", "give me a quick summary of this site"], b_summarize_url),
    Intent("calc", "calculate", [
        "what is 12 times 8", "how much is 15 divided by 3", "calculate 2 plus 2", "square root of 144",
        "what is 15 percent of 240", "compute 7 squared", "whats 100 minus 37", "how much is 3 to the power of 4"],
        b_calc),
    Intent("solve", "solve an equation", [
        "solve x squared minus 4 equals 0", "find x when 2x plus 3 equals 11", "what x makes x squared equal 9",
        "solve for x in 3x minus 5 equals 10", "help me solve this equation x plus 7 equals 12",
        "figure out x if x squared equals 49"], b_solve),
    Intent("graph", "graph a function", [
        "graph sine of x", "draw a plot of x squared from -5 to 5", "show me what cosine of x looks like",
        "plot the function x cubed", "can you graph y equals 2x plus 1", "visualize tangent of x between -3 and 3",
        "make a graph of x squared and x cubed", "chart the curve sqrt of x"], b_graph),
    Intent("add_todo", "add a task to your to-do list", [
        "add buy servo motors to my to-do list", "remind me to order the relay board",
        "I need to remember to solder the header pins", "put calibrate the sensor on my todo list",
        "todo: write the readme", "note to self, test the enclosure fit", "add a task to email the supplier",
        "don't forget to back up the firmware", "I have to finish the wiring diagram by friday",
        "create a to-do to review the schematic", "jot down check battery voltage on my list",
        "remind me to call the machine shop tomorrow", "stick check the battery on my list",
        "throw order standoffs on the to-do list", "add flash the bootloader to my task list",
        "I should probably label the cables"], b_add_todo),
    Intent("list_todos", "show your to-do list", [
        "what's on my to-do list", "show my tasks", "what do I have to get done", "what's left to do",
        "list my todos", "what's due today", "do I have anything overdue", "show me everything on my task list",
        "what tasks are open", "what are my open tasks", "anything due this week", "show my to do list",
        "show me my open items", "what's still on the list"], b_list_todos),
    Intent("complete_todo", "mark a task as done", [
        "mark order servos as done", "I finished the wiring", "tick off the relay task", "cross off calibrate sensor",
        "done with the readme", "mark task 3 as complete", "I completed the enclosure design",
        "finished soldering the headers", "check off the first task on my list", "the schematic review is done",
        "I'm finished with the soldering", "wrapped up the enclosure design, mark it done"], b_complete_todo),
    Intent("time", "tell the time", [
        "what time is it", "tell me the time", "do you know what time it is", "current time please",
        "what's the time right now", "got the time"], _static("time")),
    Intent("date", "tell the date", [
        "what's the date today", "what day is it", "tell me today's date", "what is today's date",
        "which day of the month is it", "what's today"], _static("date")),
    Intent("weather", "show the weather", [
        "how's the weather", "what's the weather like", "is it going to rain", "how hot is it outside",
        "give me the weather report", "check the temperature"], _static("weather")),
    Intent("help", "list commands", [
        "what can you do", "help me", "what commands do you have", "show me the available commands",
        "how do I use you", "I'm lost, what are my options"], _static("help")),
    Intent("exit", "shut AXIS down", [
        "shut down", "goodbye", "I'm done for today", "close the assistant", "exit please",
        "turn yourself off", "see you later", "quit"], _static("exit"), risky=True),
    Intent("open_app", "open an application", [
        "launch spotify", "open up visual studio code for me", "fire up the arduino ide", "start vlc",
        "can you run firefox", "pull up the terminal app", "I want to use blender"], b_open_app),
    Intent("close_app", "close an application", [
        "close spotify", "quit vlc", "shut down the arduino ide", "kill the terminal app", "close out of firefox",
        "stop blender"], b_close_app, risky=True),
]

_MORE_SEEDS = {
    "create_project": ["begin a new project", "I'm starting a project about home automation",
                       "new project for my greenhouse controller", "create a fresh project called telescope mount",
                       "could you set up a project for the quadcopter", "start a project",
                       "let's begin something new, call it clock radio"],
    "new_file": ["create a python file", "make a pdf", "I need a markdown document for my meeting notes",
                 "generate a text file called checklist", "create an arduino sketch called blink",
                 "give me a word document for the report", "new python script for the sensor code",
                 "make me a file called config in json", "can you make a docx"],
    "new_folder": ["create a folder", "make a directory for datasheets", "I want a new folder named references",
                   "new folder", "add a directory called renders", "set up a folder for 3d models"],
    "find_file": ["find my notes", "where is the pdf", "locate a file called schematic",
                  "look for the folder named backups", "where did I save that python script",
                  "I lost my datasheet, can you find it", "search for files about the camera",
                  "find the markdown file with my meeting notes", "which folder has the images"],
    "list_projects": ["show projects", "what have I got going", "which projects exist",
                      "display all of my projects", "what projects are there", "show me what I'm building"],
    "show_project": ["how's the thermostat project going", "give me the details on that project",
                     "show me project info", "what's the progress on the greenhouse project",
                     "status of the current project", "summarize my project", "tell me about this project"],
    "open_project": ["switch projects to the greenhouse", "I'm going to work on the telescope project",
                     "open the thermostat project", "activate the greenhouse project",
                     "set the active project to quadcopter", "back to the telescope project",
                     "change to the thermostat project"],
    "log_work": ["I spent 3 hours on the firmware", "log an hour for soldering", "record 25 minutes of testing",
                 "I did two hours of wiring", "add 5 hours to this project for debugging", "track 15 minutes",
                 "I just worked an hour on the case design", "put 2 hours of coding on the project"],
    "add_component": ["add a stepper motor to the project", "the build includes an oled screen",
                      "I'm also using a 3d printed bracket and a bearing", "add a relay board to the parts",
                      "include a gps module in the components", "this uses an arduino nano",
                      "list a temperature sensor and a fan as components"],
    "web_search": ["google it", "search for pid controllers", "look up what a mosfet does",
                   "find out online how stepper motors work", "search the internet for 3d printing tips",
                   "do a web search on lora range", "can you google arduino pwm pins", "look this up online",
                   "search the web", "google"],
    "research": ["research", "do research on solar charge controllers and save it",
                 "write a report about brushless motors", "compile a document on lora networking with sources",
                 "I need a research summary on thermal management", "investigate lidar and save notes",
                 "put together a report on microcontroller power consumption", "study can bus and write up the sources"],
    "summarize_url": ["summarize", "summarize this link", "give me a summary of this webpage", "tl;dr",
                      "what is this article about", "read this url and give me the main points",
                      "sum up this post https://blog.example.com/x", "can you condense this page"],
    "calc": ["what's 9 plus 16", "calculate 45 divided by 5", "how much is 8 times 7",
             "what is 20 percent of 150", "compute the square root of 49", "add 12 and 30", "multiply 6 by 7",
             "what is 2 to the power of 10", "subtract 15 from 40"],
    "solve": ["solve 3x plus 2 equals 20", "what is x if x plus 4 equals 10", "find the value of x in x squared equals 16",
              "solve this equation for me", "what value of x satisfies 2x minus 1 equals 9",
              "work out x when 5x equals 35"],
    "graph": ["graph", "plot x squared", "draw me a graph of sine of x", "show me the graph of x cubed from -2 to 2",
              "graph y equals x plus 3", "visualize the function cosine of x", "plot sin x between -6 and 6",
              "I want to see what x to the power of 3 looks like"],
    "time": ["can you tell me the time", "time check", "time now", "what is the current time", "time please"],
    "date": ["what's the date", "tell me the date", "what day of the week is it", "today's date please",
             "what is the date today", "date"],
    "weather": ["weather", "what's it like outside", "is it raining", "will it be sunny",
                "temperature outside", "do I need a jacket today", "is it warm out", "weather forecast"],
    "help": ["help", "what can I say to you", "list your commands", "how does this work",
             "what do you know how to do", "show help"],
    "exit": ["exit", "bye", "stop the program", "that's it for now", "power down", "log off"],
    "open_app": ["open spotify", "launch the calculator", "run vlc for me", "start up photoshop",
                 "bring up the terminal", "I need to use the arduino ide", "open firefox please"],
    "close_app": ["close the terminal", "quit the arduino ide", "shut down vlc", "close firefox please",
                  "kill blender", "stop spotify", "close out of the terminal app"],
}
for _intent in INTENTS:
    _intent.seeds += _MORE_SEEDS.get(_intent.name, [])

# High-precision patterns that nudge an intent when the *frame* is unmistakable even though the content
# (a task's free text) is unlike anything seen. Each adds CUE_BONUS to that intent's similarity score.
CUE_BONUS = 0.25
_ACTION_WORDS = r"add|put|stick|throw|jot|remind|note|create|mark|tick|cross|check off|finished|completed|done|forget"
_CUES = {
    "add_todo": (
        r"\bremind me (?:to|about)\b", r"\bremember to\b", r"\bnote to self\b", r"\b(?:don'?t|do not) (?:let me )?forget\b",
        r"\b(?:add|put|stick|throw|jot down|write down)\b.+\b(?:to-?do|todo|task)s?(?: list)?\b",
        r"^(?:to-?do|todo|task)s?\s*[:\-]", r"\b(?:add|create|make) (?:a |an )?(?:to-?do|todo|task)\b"),
    "list_todos": (
        r"^(?!.*\b(?:" + _ACTION_WORDS + r")\b).*\b(?:to-?do|todo|task)s?\b",
        r"\b(?:what'?s?|anything|show me|which)\b.*\b(?:overdue|due today|due tomorrow|due this week|outstanding)\b",
        r"\bwhat'?s? (?:is )?(?:left|remaining|outstanding|overdue)\b(?!.*\b(?:battery|disk|space|storage)\b)"),
    "complete_todo": (
        r"\b(?:mark|tick|cross|check|strike)\b.*\b(?:off|done|complete|completed|finished)\b",
        r"^(?!.*\b(?:what|which|how|any|have i|did i)\b).*\b(?:finished|completed|wrapped up|knocked out|done with)\b",
        r"\b(?:is|are) (?:now )?(?:done|complete|completed|finished)\b"),
}
_CUES_COMPILED = {name: [re.compile(p) for p in pats] for name, pats in _CUES.items()}


def cue_bonus(text):
    low = text.lower().replace("\u2019", "'")
    return {name: CUE_BONUS for name, pats in _CUES_COMPILED.items() if any(p.search(low) for p in pats)}


BY_NAME = {i.name: i for i in INTENTS}

# Map an ordinary AXIS command back to its intent, so a command you type
# after a miss ("teach me") can be learned against the right intent.
_TODO_SUBS = (r"done|x|check|finish|complete|finished|undone|reopen|uncheck|rm|remove|del|delete|edit|due|pri|"
              r"priority|clear|undo|help|list|ls|show|view")
_COMMAND_PATTERNS = [
    (r"^(todo|todos|task|tasks)\s+(done|x|check|finish|complete|finished)\b", "complete_todo"),
    (r"^(todo|todos|task|tasks)\s*$|^(todo|todos|task|tasks)\s+(list|ls|show|view)\b", "list_todos"),
    (r"^(todo|task)s?\s+(add|new)\b|^(todo|task)s?\s+(?!(?:" + _TODO_SUBS + r")\b)\S", "add_todo"),
    (r"^project create\b", "create_project"), (r"^project list\b", "list_projects"),
    (r"^project show\b", "show_project"), (r"^project open\b", "open_project"),
    (r"^project log\b", "log_work"), (r"^project add\b", "add_component"),
    (r"^new folder\b", "new_folder"), (r"^(new|create|make) \S+", "new_file"),
    (r"^(find (file|folder)|locate)\b", "find_file"), (r"^search\b", "web_search"),
    (r"^research\b", "research"), (r"^summarize\b", "summarize_url"), (r"^calc\b", "calc"),
    (r"^solve\b", "solve"), (r"^(graph|plot)\b", "graph"), (r"^time$", "time"), (r"^date$", "date"),
    (r"^weather\b", "weather"), (r"^help$", "help"), (r"^exit$", "exit"),
    (r"^open\b", "open_app"), (r"^close\b", "close_app"),
]


def intent_for_command(command):
    c = command.strip().lower()
    for pattern, name in _COMMAND_PATTERNS:
        if re.match(pattern, c):
            return name
    return None
