import html
import json
import os
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
DATA_ROOT = ROOT / ".axis_state"
DATA_ROOT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("AXIS_PROJECTS_DIR", str(DATA_ROOT / "projects"))
os.environ.setdefault("AXIS_MEMORY_DB", str(DATA_ROOT / "memory.sqlite3"))
os.environ.setdefault("AXIS_NLU_DB", str(DATA_ROOT / "nlu.sqlite3"))
os.environ.setdefault("AXIS_RESEARCH_DIR", str(DATA_ROOT / "research"))
os.environ.setdefault("AXIS_GRAPH_DIR", str(DATA_ROOT / "graphs"))
os.environ.setdefault("AXIS_LOG_DIR", str(DATA_ROOT / "logs"))
os.environ.setdefault("AXIS_NO_OPEN", "1")
os.environ.setdefault("MPLCONFIGDIR", str(DATA_ROOT / "cache" / "matplotlib"))
os.environ.setdefault("XDG_CACHE_HOME", str(DATA_ROOT / "cache"))

import streamlit.components.v1 as components
from core import parser
from gui import data
from internet import research, web
from mathtools import graph
from memory import memory_handler
from memory.memory_handler import AXISMemory
from nlu import engine as nlu_engine
from nlu import handler as nlu_handler

st.set_page_config(page_title="AXIS", page_icon="A", layout="wide")

STYLE = """
<style>
:root { color-scheme: dark; }
.stApp { background: #111214; color: #f0f0f1; }
[data-testid="stSidebar"] { background: #151618; border-right: 1px solid #2d2f33; }
[data-testid="stHeader"] { background: #111214; }
h1, h2, h3 { letter-spacing: -.03em; }
.axis-eyebrow { color: #5795ff; font-size: .68rem; font-weight: 700; letter-spacing: .14em; margin-bottom: .35rem; }
.axis-card { background: #191a1d; border: 1px solid #2d2f33; border-radius: 10px; padding: 18px; min-height: 98px; }
.axis-card-label { color: #999a9e; font-size: .72rem; text-transform: uppercase; letter-spacing: .1em; }
.axis-card-value { font-size: 1.35rem; font-weight: 600; margin-top: .35rem; }
.axis-local { color: #a0a1a4; font-size: .72rem; }
div.stButton > button { border-radius: 7px; }
div.stButton > button[kind="primary"] { background: #5795ff; border-color: #5795ff; }
pre { border: 1px solid #2d2f33 !important; }
</style>
"""
st.markdown(STYLE, unsafe_allow_html=True)


@st.cache_resource
def runtime_lock():
    return threading.RLock()


LOCK = runtime_lock()
BLOCKED_COMMANDS = {"open", "close", "desktop", "mute", "unmute", "volume", "increase", "decrease", "exit"}


def session_workspace():
    if "axis_workspace_id" not in st.session_state:
        st.session_state.axis_workspace_id = uuid.uuid4().hex
    path = DATA_ROOT / "sessions" / st.session_state.axis_workspace_id
    path.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def runtime_scope(workspace):
    env_keys = {
        "AXIS_PROJECTS_DIR": str(workspace / "projects"),
        "AXIS_MEMORY_DB": str(workspace / "memory.sqlite3"),
        "AXIS_NLU_DB": str(workspace / "nlu.sqlite3"),
        "AXIS_RESEARCH_DIR": str(workspace / "research"),
        "AXIS_GRAPH_DIR": str(workspace / "graphs"),
        "AXIS_LOG_DIR": str(workspace / "logs"),
        "AXIS_NO_OPEN": "1",
        "MPLCONFIGDIR": str(workspace / "cache" / "matplotlib"),
        "XDG_CACHE_HOME": str(workspace / "cache"),
    }
    with LOCK:
        previous_env = {key: os.environ.get(key) for key in env_keys}
        previous_dispatch = parser._dispatch
        previous_state = nlu_handler._state
        previous_memory = memory_handler.mem
        previous_graph_dir = graph.GRAPH_DIR
        previous_research_dir = research.RESEARCH_DIR
        for key, value in env_keys.items():
            os.environ[key] = value
        (workspace / "cache" / "matplotlib").mkdir(parents=True, exist_ok=True)
        (workspace / "cache").mkdir(parents=True, exist_ok=True)
        graph.GRAPH_DIR = env_keys["AXIS_GRAPH_DIR"]
        research.RESEARCH_DIR = env_keys["AXIS_RESEARCH_DIR"]
        memory_handler.mem = AXISMemory(env_keys["AXIS_MEMORY_DB"])
        nlu_engine.reset_engine()
        nlu_handler._state = st.session_state.get("axis_nlu_state", {"pending": None, "last_auto": None, "last": None})

        def guarded_dispatch(raw):
            words = raw.strip().lower().split()
            if not words:
                return parser.UNKNOWN
            if words[0] in BLOCKED_COMMANDS:
                return "That desktop control is unavailable in the hosted demo."
            if words[0] == "find" and words[-1] in {"anywhere", "everywhere"}:
                return "Search is limited to this session's AXIS project workspace."
            if words[0] == "summarize":
                return "Fetching an arbitrary URL is disabled in the hosted demo. Use web search or topic research."
            if words[0] == "research":
                try:
                    return safe_research(raw)
                except Exception as exc:
                    return f"Research error: {type(exc).__name__}: {exc}"
            return previous_dispatch(raw)

        parser._dispatch = guarded_dispatch
        try:
            yield
        finally:
            st.session_state.axis_nlu_state = nlu_handler._state
            nlu_handler._state = previous_state
            parser._dispatch = previous_dispatch
            memory_handler.mem.close()
            memory_handler.mem = previous_memory
            graph.GRAPH_DIR = previous_graph_dir
            research.RESEARCH_DIR = previous_research_dir
            nlu_engine.reset_engine()
            for key, value in previous_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def read_snapshot(workspace):
    with runtime_scope(workspace):
        snap = data.snapshot()
        return {
            "projects": snap["projects"],
            "current_name": snap["current_name"],
            "file_count": snap["file_count"],
            "files": snap["files"],
        }


def run_command(command, workspace):
    with runtime_scope(workspace):
        try:
            response = str(parser.handle_input(command))
            newest_graph = None
            graph_dir = Path(os.environ["AXIS_GRAPH_DIR"])
            words = command.strip().lower().split()
            is_graph = bool(words) and words[0] in {"graph", "plot", "bar"}
            if is_graph and graph_dir.exists():
                graphs = sorted(graph_dir.glob("*.png"), key=lambda item: item.stat().st_mtime)
                if graphs:
                    newest_graph = graphs[-1]
            return response, newest_graph
        except Exception as exc:
            return f"AXIS error: {type(exc).__name__}: {exc}", None


def safe_research(raw):
    parts = raw.strip().split(None, 1)
    arg = parts[1].strip() if len(parts) > 1 else ""
    if not arg:
        return "Usage: research <topic> | research list | research find <text> | research show <name>"
    sub, _, rest = arg.partition(" ")
    rest = rest.strip()
    if sub.lower() == "list" and not rest:
        return research.list_reports()
    if sub.lower() == "find":
        return research.find_reports(rest)
    if sub.lower() == "show":
        return research.show_report(rest)
    entries = web.web_search(arg)
    if not entries:
        return f"No search results found for '{arg}'."
    entries = [{**item, "summary": item["snippet"] or "No search snippet was provided.", "ok": bool(item["snippet"])} for item in entries]
    Path(research.RESEARCH_DIR).mkdir(parents=True, exist_ok=True)
    base = os.path.join(research.RESEARCH_DIR, f"{research.slugify(arg)}-{datetime.now():%Y%m%d}")
    path = research._unique_path(base)
    Path(path).write_text(research.build_report(arg, entries), encoding="utf-8")
    return f"Research on '{arg}' saved to {Path(path).name} ({len(entries)} search snippets)."


def render_speech(text):
    encoded = json.dumps(text).replace("</", "<\\/")
    components.html(
        f"""<script>
        const text = {encoded};
        if (window.parent.speechSynthesis) {{
          window.parent.speechSynthesis.cancel();
          const voice = new window.parent.SpeechSynthesisUtterance(text);
          voice.rate = 0.94;
          voice.pitch = 0.96;
          const choices = window.parent.speechSynthesis.getVoices();
          voice.voice = choices.find(item => /^en-GB/i.test(item.lang)) || choices.find(item => /^en/i.test(item.lang)) || null;
          window.parent.speechSynthesis.speak(voice);
        }}
        </script>""",
        height=0,
    )


def transcribe(audio):
    import speech_recognition as sr
    recognizer = sr.Recognizer()
    with sr.AudioFile(audio) as source:
        recording = recognizer.record(source)
    return recognizer.recognize_google(recording)


workspace = session_workspace()
try:
    snapshot = read_snapshot(workspace)
except Exception as exc:
    snapshot = {"projects": [], "current_name": None, "file_count": 0, "files": []}
    st.error(f"Workspace unavailable: {exc}")

with st.sidebar:
    st.markdown("# AXIS")
    st.caption("Personal workspace")
    st.markdown("### Commands")
    shortcuts = [
        ("Projects", "project list"),
        ("Create a project", "project create "),
        ("Create a file", "new "),
        ("Find a file", "find file "),
        ("Calculate", "calc "),
        ("Solve", "solve "),
        ("Differentiate", "diff "),
        ("Integrate", "integrate "),
        ("Plot", "graph "),
        ("Web search", "search "),
        ("Memory", "remember "),
        ("Weather", "weather "),
        ("Help", "help"),
    ]
    for label, command in shortcuts:
        if st.button(label, key=f"shortcut-{label}", use_container_width=True):
            st.session_state.axis_prefill = command
    st.divider()
    st.caption("Sandboxed session")
    st.caption("Files are private to this browser session and live only on the demo server.")

st.markdown('<div class="axis-eyebrow">AXIS · HOSTED DEMO</div>', unsafe_allow_html=True)
st.title("Your workspace, ready.")
st.caption("Projects, calculations, plots, memory, and web search in an isolated session.")

metrics = st.columns(4)
try:
    import psutil
    metric_values = [
        ("Projects", str(len(snapshot["projects"]))),
        ("Active project", snapshot["current_name"] or "None"),
        ("Workspace files", str(snapshot["file_count"])),
        ("Demo server memory", f"{psutil.virtual_memory().percent:.0f}%"),
    ]
except Exception:
    metric_values = [("Projects", str(len(snapshot["projects"]))), ("Active project", snapshot["current_name"] or "None"), ("Workspace files", str(snapshot["file_count"])), ("Demo server", "Ready")]
for column, (label, value) in zip(metrics, metric_values):
    with column:
        st.markdown(f'<div class="axis-card"><div class="axis-card-label">{html.escape(label)}</div><div class="axis-card-value">{html.escape(value)}</div></div>', unsafe_allow_html=True)

left, right = st.columns([1.65, 1])
with left:
    st.subheader("AXIS console")
    st.caption("The desktop app runs locally; this hosted version keeps commands in a per-session workspace.")
    history = st.session_state.setdefault("axis_history", [])
    for item in history:
        with st.chat_message(item["role"]):
            st.text(item["text"])
            if item.get("graph") and Path(item["graph"]).is_file():
                st.image(item["graph"], use_container_width=True)
    pending = st.session_state.pop("axis_prefill", None)
    command = st.chat_input("Ask AXIS or enter a command")
    if pending is not None:
        with st.form("prefilled-command"):
            edited = st.text_input("Command", value=pending)
            submitted = st.form_submit_button("Run command", type="primary")
        if submitted:
            command = edited
    if command:
        history.append({"role": "user", "text": command})
        with st.spinner("AXIS is working…"):
            answer, graph_path = run_command(command, workspace)
        entry = {"role": "assistant", "text": answer}
        if graph_path:
            entry["graph"] = str(graph_path)
        history.append(entry)
        st.rerun()
    if history and st.button("Speak latest answer", key="speak-latest"):
        render_speech(history[-1]["text"])
    audio = st.audio_input("Talk to AXIS", sample_rate=16000)
    if audio and st.button("Transcribe", key="transcribe"):
        try:
            st.session_state.axis_prefill = transcribe(audio)
            st.rerun()
        except Exception as exc:
            st.error(f"Voice input unavailable: {exc}")

with right:
    st.subheader("Workspace")
    st.write(snapshot["current_name"] or "No active project")
    st.caption(f"{len(snapshot['projects'])} projects · {snapshot['file_count']} files")
    if snapshot["projects"]:
        st.dataframe(
            [{"Project": item["name"], "Components": item["components"], "Hours": item["hours"]} for item in snapshot["projects"]],
            hide_index=True,
            use_container_width=True,
        )
    st.markdown("#### Recent files")
    if snapshot["files"]:
        for path in snapshot["files"][:8]:
            file_path = Path(path)
            if file_path.is_file():
                st.download_button(file_path.name, file_path.read_bytes(), file_name=file_path.name, key=f"download-{file_path}", use_container_width=True)
    else:
        st.caption("Create a project and files with AXIS commands.")
    st.info("Hosted sandbox: app, volume, and desktop controls are disabled. Topic research uses search snippets only; project files stay inside this session.")
