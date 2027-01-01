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

st.set_page_config(page_title="AXIS", page_icon="A", layout="wide", initial_sidebar_state="expanded")

STYLE = """
<style>
:root { color-scheme: dark; }
.stApp { background: #111214; color: #ededee; }
[data-testid="stSidebar"] { background: #151618; border-right: 1px solid #292b2e; }
[data-testid="stHeader"] { background: #111214; }
[data-testid="stMainBlockContainer"] { max-width: 1680px; padding-top: 1.4rem; }
h1,h2,h3 { letter-spacing: -.035em; }
.axis-head { display:flex; align-items:center; gap:13px; margin:0 0 3px; }
.axis-mark { width:34px;height:34px;border:1px solid #5795ff;border-radius:50%;display:grid;place-items:center;color:#5795ff;font-weight:600;font-size:17px; }
.axis-name { font-size:1.25rem;font-weight:650;letter-spacing:.08em; }
.axis-sub { color:#919397;font-size:.76rem;letter-spacing:.04em; }
.axis-eyebrow { color:#5795ff;font-size:.65rem;font-weight:650;letter-spacing:.15em;text-transform:uppercase;margin-bottom:.25rem; }
.axis-panel { background:#17181a;border:1px solid #2c2e32;border-radius:8px;padding:15px 16px 13px;margin:0 0 12px; }
.axis-panel-title { color:#a7a8ab;font-size:.66rem;letter-spacing:.12em;text-transform:uppercase;margin-bottom:12px; }
.axis-metric { background:#17181a;border:1px solid #2c2e32;border-radius:8px;padding:13px 15px;min-height:78px; }
.axis-label { color:#999a9e;font-size:.65rem;letter-spacing:.1em;text-transform:uppercase; }
.axis-value { color:#f0f0f1;font-size:1.13rem;font-weight:600;margin-top:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis; }
.axis-small { color:#898a8e;font-size:.72rem; }
.axis-core { display:flex;align-items:center;gap:14px;padding:4px 0 12px; }
.axis-ring { width:55px;height:55px;border:1px solid #3a3c40;border-radius:50%;position:relative;flex:none; }
.axis-ring:before { content:"";position:absolute;inset:7px;border:1px solid #5795ff;border-radius:50%;opacity:.8; }
.axis-ring:after { content:"";position:absolute;width:5px;height:5px;border-radius:50%;background:#5795ff;top:24px;left:24px; }
.axis-status { font-size:.73rem;letter-spacing:.09em;color:#d6d7d9; }
.axis-status span { color:#5795ff; }
div.stButton > button { border-radius:6px; }
div.stButton > button[kind="primary"] { background:#5795ff;border-color:#5795ff;color:#101114; }
pre { border:1px solid #2c2e32!important; }
hr { border-color:#292b2e!important; }
[data-testid="stChatMessage"] { background:#17181a;border:1px solid #292b2e;border-radius:8px; }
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
        old_env = {key: os.environ.get(key) for key in env_keys}
        old_dispatch, old_state, old_memory = parser._dispatch, nlu_handler._state, memory_handler.mem
        old_graph_dir, old_research_dir = graph.GRAPH_DIR, research.RESEARCH_DIR
        for key, value in env_keys.items():
            os.environ[key] = value
        (workspace / "cache" / "matplotlib").mkdir(parents=True, exist_ok=True)
        (workspace / "cache").mkdir(parents=True, exist_ok=True)
        graph.GRAPH_DIR, research.RESEARCH_DIR = env_keys["AXIS_GRAPH_DIR"], env_keys["AXIS_RESEARCH_DIR"]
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
            return old_dispatch(raw)

        parser._dispatch = guarded_dispatch
        try:
            yield
        finally:
            st.session_state.axis_nlu_state = nlu_handler._state
            nlu_handler._state = old_state
            parser._dispatch = old_dispatch
            memory_handler.mem.close()
            memory_handler.mem = old_memory
            graph.GRAPH_DIR, research.RESEARCH_DIR = old_graph_dir, old_research_dir
            nlu_engine.reset_engine()
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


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


def run_command(command, workspace):
    with runtime_scope(workspace):
        try:
            answer = str(parser.handle_input(command))
            graph_dir = Path(os.environ["AXIS_GRAPH_DIR"])
            words = command.strip().lower().split()
            graph_path = None
            if words and words[0] in {"graph", "plot", "bar"} and graph_dir.exists():
                images = sorted(graph_dir.glob("*.png"), key=lambda item: item.stat().st_mtime)
                graph_path = images[-1] if images else None
            return answer, graph_path
        except Exception as exc:
            return f"AXIS error: {type(exc).__name__}: {exc}", None


def transcribe(audio):
    import speech_recognition as sr
    recognizer = sr.Recognizer()
    with sr.AudioFile(audio) as source:
        recording = recognizer.record(source)
    return recognizer.recognize_google(recording)


def speak(text):
    encoded = json.dumps(text).replace("</", "<\\/")
    components.html(
        f"""<script>
        const message = {encoded};
        const synth = window.parent.speechSynthesis;
        if (synth) {{ synth.cancel(); const utterance = new SpeechSynthesisUtterance(message);
          const voices = synth.getVoices();
          utterance.voice = voices.find(v => /^en-GB/i.test(v.lang)) || voices.find(v => /^en/i.test(v.lang)) || null;
          utterance.rate = 0.94; utterance.pitch = 0.96; synth.speak(utterance); }}
        </script>""",
        height=0,
    )


def issue(command, workspace):
    history = st.session_state.setdefault("axis_history", [])
    history.append({"role": "user", "text": command})
    with st.spinner("AXIS is working…"):
        answer, graph_path = run_command(command, workspace)
    item = {"role": "assistant", "text": answer}
    if graph_path:
        item["graph"] = str(graph_path)
    history.append(item)
    st.session_state.axis_last_answer = answer
    st.rerun()


workspace = session_workspace()
with runtime_scope(workspace):
    snapshot = data.snapshot()

try:
    import psutil
    cpu = psutil.cpu_percent(interval=None)
    memory = psutil.virtual_memory().percent
    disk = psutil.disk_usage("/").percent
    server_status = "ONLINE"
except Exception:
    cpu = memory = disk = 0
    server_status = "READY"

with st.sidebar:
    st.markdown('<div class="axis-head"><div class="axis-mark">A</div><div><div class="axis-name">AXIS</div><div class="axis-sub">PERSONAL WORKSPACE</div></div></div>', unsafe_allow_html=True)
    st.divider()
    st.markdown('<div class="axis-eyebrow">Command deck</div>', unsafe_allow_html=True)
    shortcuts = [
        ("Projects", "project list"), ("Create project", "project create "),
        ("Create file", "new "), ("Find file", "find file "),
        ("Calculate", "calc "), ("Solve", "solve "),
        ("Differentiate", "diff "), ("Integrate", "integrate "),
        ("Web search", "search "), ("Research", "research "),
        ("Memory", "remember "), ("Weather", "weather "), ("Help", "help"),
    ]
    for label, command in shortcuts:
        if st.button(label, key=f"shortcut-{label}", use_container_width=True):
            st.session_state.axis_prefill = command
    st.divider()
    st.caption("SESSION SANDBOX")
    st.caption("Files and memory are private to this browser session.")

st.markdown('<div class="axis-eyebrow">AXIS · INTEGRATED DASHBOARD</div>', unsafe_allow_html=True)
st.markdown('<div class="axis-head"><div class="axis-name" style="font-size:1.65rem;letter-spacing:-.04em">Workspace overview</div><div class="axis-sub">LOCAL INTERFACE · SESSION ISOLATED</div></div>', unsafe_allow_html=True)
st.write("")

metrics = st.columns(4)
metric_values = [
    ("System", server_status), ("CPU load", f"{cpu:.0f}%"),
    ("Memory", f"{memory:.0f}%"), ("Active project", snapshot["current_name"] or "None"),
]
for col, (label, value) in zip(metrics, metric_values):
    col.markdown(f'<div class="axis-metric"><div class="axis-label">{html.escape(label)}</div><div class="axis-value">{html.escape(value)}</div></div>', unsafe_allow_html=True)

st.write("")
left, center, right = st.columns([1.02, 1.5, 1.06], gap="medium")

with left:
    st.markdown('<div class="axis-panel"><div class="axis-panel-title">System monitor</div>', unsafe_allow_html=True)
    st.caption(f"Disk usage · {disk:.0f}%")
    st.progress(min(max(disk / 100, 0.0), 1.0))
    st.caption("Host metrics describe the demo server when deployed.")
    st.markdown("</div>", unsafe_allow_html=True)
    st.markdown('<div class="axis-panel"><div class="axis-panel-title">Activity · 12 weeks</div>', unsafe_allow_html=True)
    heat = snapshot.get("heatmap", {})
    days = sorted(heat.items())[-84:]
    if days:
        st.bar_chart({"Actions": [n for _, n in days]}, height=142, use_container_width=True)
    else:
        st.caption("Project activity will appear here.")
    st.markdown("</div>", unsafe_allow_html=True)
    st.markdown('<div class="axis-panel"><div class="axis-panel-title">Workspace totals</div>', unsafe_allow_html=True)
    a, b = st.columns(2)
    a.metric("Projects", len(snapshot["projects"]))
    b.metric("Files", snapshot["file_count"])
    st.markdown("</div>", unsafe_allow_html=True)

with center:
    st.markdown('<div class="axis-panel"><div class="axis-panel-title">AXIS core</div><div class="axis-core"><div class="axis-ring"></div><div><div class="axis-status"><span>●</span> STANDING BY</div><div class="axis-small">Command engine ready</div></div></div>', unsafe_allow_html=True)
    st.markdown('<div class="axis-panel-title">Command console</div>', unsafe_allow_html=True)
    history = st.session_state.setdefault("axis_history", [])
    if history:
        for item in history[-6:]:
            with st.chat_message(item["role"]):
                st.markdown(item["text"])
                if item.get("graph") and Path(item["graph"]).is_file():
                    st.image(item["graph"], use_container_width=True)
    else:
        st.caption("Type a command or ask AXIS to get started. Try `help` or `project create Field Notes`.")
    st.markdown("</div>", unsafe_allow_html=True)

    with st.form("axis-command", clear_on_submit=True):
        first = st.columns([1, 5])
        if first[0].form_submit_button("⌕ Plot function"):
            st.session_state.axis_prefill = "graph "
            st.rerun()
        command_value = st.text_input("Command", value=st.session_state.pop("axis_prefill", ""), placeholder="Ask AXIS or enter a command", label_visibility="collapsed")
        run = st.form_submit_button("Run command", type="primary", use_container_width=True)
    if run and command_value.strip():
        issue(command_value.strip(), workspace)
    speech_cols = st.columns([1, 1, 2])
    if speech_cols[0].button("Speak answer", use_container_width=True, disabled=not history):
        speak(st.session_state.get("axis_last_answer", history[-1]["text"] if history else ""))
    audio = speech_cols[1].audio_input("Talk", sample_rate=16000, label_visibility="collapsed")
    if audio and speech_cols[1].button("Use voice input", key="use-voice", use_container_width=True):
        try:
            st.session_state.axis_prefill = transcribe(audio)
            st.rerun()
        except Exception as exc:
            st.error(f"Voice input unavailable: {exc}")

    st.markdown('<div class="axis-panel"><div class="axis-panel-title">Function plotter</div>', unsafe_allow_html=True)
    with st.form("axis-plot"):
        expression = st.text_input("Function", value="sin(x)", placeholder="e.g. sin(x), x^2")
        bounds = st.columns(2)
        lower = bounds[0].number_input("From", value=-10.0)
        upper = bounds[1].number_input("To", value=10.0)
        draw = st.form_submit_button("Plot function", use_container_width=True)
    if draw:
        issue(f"graph {expression} from {lower} to {upper}", workspace)
    st.markdown("</div>", unsafe_allow_html=True)

with right:
    st.markdown('<div class="axis-panel"><div class="axis-panel-title">Projects</div>', unsafe_allow_html=True)
    projects = snapshot["projects"]
    if projects:
        st.dataframe(
            [{"Project": item["name"], "Parts": item["components"], "Hours": item["hours"]} for item in projects],
            hide_index=True,
            use_container_width=True,
            height=min(280, 42 + len(projects) * 36),
        )
        st.caption(f"{len(projects)} projects · {snapshot['file_count']} files in active project")
    else:
        st.caption("No projects yet. Create one from the command deck.")
    st.markdown("</div>", unsafe_allow_html=True)
    st.markdown('<div class="axis-panel"><div class="axis-panel-title">File sandbox</div>', unsafe_allow_html=True)
    files = snapshot["files"]
    if files:
        for path in files[:7]:
            file_path = Path(path)
            if file_path.is_file():
                st.download_button(file_path.name, file_path.read_bytes(), file_name=file_path.name, key=f"download-{file_path}", use_container_width=True)
    else:
        st.caption("Files created in the active project will appear here.")
    st.markdown("</div>", unsafe_allow_html=True)
    st.markdown('<div class="axis-panel"><div class="axis-panel-title">Recent activity</div>', unsafe_allow_html=True)
    recent = snapshot.get("recent", [])
    if recent:
        for stamp, _name, _hours, note in recent[:5]:
            st.caption(f"{stamp}  ·  {note}")
    else:
        st.caption("No recent project activity.")
    st.markdown("</div>", unsafe_allow_html=True)

st.caption("Hosted sessions use isolated project storage. Desktop controls and arbitrary URL fetching are unavailable in the browser demo.")
