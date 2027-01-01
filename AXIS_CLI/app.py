import html
import json
import math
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

st.set_page_config(page_title="AXIS", page_icon="A", layout="wide", initial_sidebar_state="collapsed")

STYLE = """
<style>
:root { color-scheme: dark; }
.stApp { background: #111214; color: #ededee; }
[data-testid="stSidebar"] { background: #151618; border-right: 1px solid #292b2e; }
[data-testid="stHeader"] { background: #111214; }
[data-testid="stMainBlockContainer"] { max-width: 100%; padding: 1rem 1.2rem 1.5rem; }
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
div[role="radiogroup"] { gap:.4rem; }
div[role="radiogroup"] label { border:1px solid #292b2e; background:#17181a; border-radius:999px; padding:5px 13px; }
div[role="radiogroup"] label:has(input:checked) { border-color:#5795ff; color:#5795ff; }
[data-testid="stChatMessage"] { background:#17181a;border:1px solid #292b2e;border-radius:8px; }
.axis-topbrand {display:flex;align-items:center;gap:12px;height:40px;font-size:1rem;letter-spacing:.12em}
.axis-led {width:9px;height:9px;border-radius:50%;background:#e7e8ea;display:inline-block}
.axis-project-badge {display:inline-block;margin-top:2px;padding:6px 15px;border:1px solid #33363a;border-radius:20px;background:#191a1c;color:#a4a5a8;font-size:.68rem;font-weight:700;letter-spacing:.12em}
.axis-topright {display:flex;justify-content:flex-end;gap:26px;height:40px;align-items:center;color:#999a9e;font-size:1rem}
.axis-command-orb {height:52px;width:52px;margin:5px auto;border:2px solid #5795ff;border-radius:50%;position:relative;box-shadow:0 0 14px #5795ff25}
.axis-command-orb:before {content:"";position:absolute;inset:6px;border:1px solid #5795ff;border-radius:50%}
.axis-command-orb span {position:absolute;left:22px;top:22px;width:5px;height:5px;background:#5795ff;border-radius:50%}
.axis-panel-title {display:flex;justify-content:space-between;color:#a7a8ab;font-size:.65rem;font-weight:700;letter-spacing:.11em;margin-bottom:.55rem}
.axis-panel-title span {color:#737579}
.axis-gauges {display:flex;justify-content:space-around;margin:8px -5px 0}
.axis-gauge {width:33%;max-width:130px}
.axis-gauge svg {width:100%;overflow:visible}
.axis-gauge-value {fill:#f0f0f1;font-size:19px;font-weight:650}
.axis-gauge-label {fill:#96979b;font-size:9px;font-weight:700;letter-spacing:1.4px}
.axis-legend {display:flex;gap:18px;color:#9b9ca0;font-size:.64rem;font-weight:700;letter-spacing:.09em;margin:3px 0 0}
.axis-legend b {color:#5795ff}
.axis-orb {display:block;width:min(100%,310px);margin:14px auto 8px}
.axis-ticks line {stroke:#696b70;stroke-width:1.5}
.axis-orb>circle:not(:first-child) {fill:none;stroke:#5795ff;stroke-width:1.3}
.axis-core-label {text-align:center;color:#5795ff;font-size:.68rem;font-weight:750;letter-spacing:.25em;margin:0 0 8px}
.axis-understanding {min-height:305px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:8px 4px}
.axis-gauge-small {font-family:ui-monospace,monospace;font-size:1.35rem;color:#f0f0f1;margin:10px 0}
.axis-understanding strong {color:#929397;font-size:.7rem;letter-spacing:.15em;margin-top:10px}
.axis-understanding p {color:#a7a8ab;font-size:.78rem;line-height:1.55;margin:22px 0 14px}
.axis-understanding code {color:#5795ff;background:transparent}
.axis-nlu-gauge {width:125px;height:72px;border:8px solid #292b2e;border-bottom-color:transparent;border-radius:100px 100px 0 0;display:flex;align-items:flex-start;justify-content:space-between;padding:3px 0;color:#77797d;font-size:.58rem;letter-spacing:.1em}
.axis-nlu-gauge b {font-size:1.3rem;color:#ddd;margin-top:16px}
.axis-learned {text-align:center;color:#77797d;font: .7rem ui-monospace,monospace;padding:5px 0 9px}
.axis-active-project {display:flex;align-items:center;gap:12px;padding:9px 10px;background:#202124;border-radius:6px;margin:3px 0 14px}
.axis-active-project i {width:3px;height:22px;background:#5795ff;border-radius:2px}
.axis-active-project b {flex:1;font-size:.8rem}
.axis-active-project span {color:#a3a4a7;font: .7rem ui-monospace,monospace}
.axis-activity-heading {display:flex;justify-content:space-between;gap:8px;color:#85868a;font-size:.58rem;font-weight:700;letter-spacing:.08em;margin:24px 0 10px}
.axis-activity-heading b {letter-spacing:0;color:#a5a6a9;font-family:ui-monospace,monospace;font-size:.61rem}
.axis-heatmap {display:grid;grid-template-columns:repeat(12,1fr);grid-template-rows:repeat(7,16px);gap:4px}
.axis-heatmap i {display:block;border-radius:4px;background:#292b2e}
.axis-heatmap i[style*="--cell-alpha:0."]:not([style*="--cell-alpha:0.00"]) {background:rgba(50,139,255,var(--cell-alpha))}
.axis-command-list {display:grid;grid-template-columns:repeat(2,minmax(95px,1fr));grid-auto-flow:row;gap:3px 18px;padding:4px 8px;color:#e2e3e5;font: .78rem ui-monospace,monospace;max-height:440px;overflow:auto}
.axis-physics {font: .68rem ui-monospace,monospace;color:#77797d;line-height:1.6}
.axis-sandbox-empty {height:210px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:8px;color:#a6a7aa;font-size:.77rem;background:repeating-linear-gradient(90deg,transparent 0 47px,#25272a 48px,#25272a 49px)}
.axis-sandbox-empty span {color:#5795ff;font: .67rem ui-monospace,monospace}
.axis-bin {text-align:center;color:#727479;font-size:.58rem;font-weight:700;letter-spacing:.18em;padding:6px 0 0}
[data-testid="stVerticalBlockBorderWrapper"] {background:#17181a;border:1px solid #2c2e32;border-radius:9px}
[data-testid="stVerticalBlockBorderWrapper"] > div {padding:10px 12px}
@media(max-width:1050px){[data-testid="stMainBlockContainer"]{padding:1rem .55rem}.axis-activity-heading{flex-direction:column}.axis-understanding{min-height:220px}}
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
        "AXIS_WEB_MODE": "1",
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
        st.session_state.axis_plot_preview = str(graph_path)
    history.append(item)
    st.session_state.axis_last_answer = answer
    st.rerun()



def gauge_svg(name, value):
    radius = 36
    circumference = 2 * 3.14159 * radius
    arc = circumference * 0.67
    filled = arc * min(100, max(0, value)) / 100
    return f"""<div class="axis-gauge"><svg viewBox="0 0 100 88" role="img" aria-label="{name} {value:.0f} percent">
      <circle cx="50" cy="47" r="{radius}" fill="none" stroke="#292b2e" stroke-width="7" stroke-dasharray="{arc:.1f} {circumference-arc:.1f}" transform="rotate(135 50 47)" stroke-linecap="round"/>
      <circle cx="50" cy="47" r="{radius}" fill="none" stroke="#c8c9cb" stroke-width="7" stroke-dasharray="{filled:.1f} {circumference-filled:.1f}" transform="rotate(135 50 47)" stroke-linecap="round"/>
      <text x="50" y="51" text-anchor="middle" class="axis-gauge-value">{value:.0f}</text><text x="50" y="82" text-anchor="middle" class="axis-gauge-label">{name}</text></svg></div>"""


def orb_svg():
    ticks = []
    for index in range(60):
        ticks.append(f'<line x1="150" y1="10" x2="150" y2="17" transform="rotate({index * 6} 150 150)"/>')
    return f"""<svg class="axis-orb" viewBox="0 0 300 300" aria-label="AXIS standing by">
      <defs><radialGradient id="orbwash"><stop stop-color="#5795ff" stop-opacity=".2"/><stop offset="1" stop-color="#5795ff" stop-opacity="0"/></radialGradient></defs>
      <circle cx="150" cy="150" r="145" fill="url(#orbwash)"/><g class="axis-ticks">{''.join(ticks)}</g>
      <circle cx="150" cy="150" r="124"/><circle cx="150" cy="150" r="92"/><circle cx="150" cy="150" r="60"/>
      <path d="M150 150 L155 28 A122 122 0 0 1 212 42 Z" fill="#5795ff" opacity=".12"/><circle cx="150" cy="150" r="9" fill="#5795ff"/>
    </svg>"""


def heatmap_html(counts):
    values = [value for _, value in sorted(counts.items())][-84:]
    values = [0] * (84 - len(values)) + values
    peak = max(values + [1])
    cells = []
    for value in values:
        opacity = 0.28 + 0.72 * value / peak if value else 0
        color = f"rgba(50,139,255,{opacity:.2f})" if value else "#292b2e"
        cells.append(f'<i style="background:{color}" title="{value} actions"></i>')
    return '<div class="axis-heatmap">' + ''.join(cells) + '</div>'


workspace = session_workspace()
with runtime_scope(workspace):
    snapshot = data.snapshot()
    learned_count, _ = nlu_engine.get_engine().store.counts()

try:
    import psutil
    cpu = psutil.cpu_percent(interval=None)
    memory = psutil.virtual_memory().percent
    disk = psutil.disk_usage("/").percent
    net = psutil.net_io_counters()
    battery = psutil.sensors_battery()
    upload = net.bytes_sent
    download = net.bytes_recv
except Exception:
    cpu = memory = disk = upload = download = 0
    battery = None

now = datetime.now()
samples = st.session_state.setdefault("axis_system_samples", [])
last_sample_time = None
if samples:
    last = samples[-1]
    try:
        last_sample_time = float(last["timestamp"])
    except (KeyError, TypeError, ValueError):
        try:
            last_sample_time = datetime.fromisoformat(last["time"]).timestamp()
        except (KeyError, TypeError, ValueError):
            samples.clear()
if last_sample_time is None or now.timestamp() - last_sample_time > 5:
    samples.append({"timestamp": now.timestamp(), "time": now.isoformat(timespec="seconds"), "CPU": cpu, "MEM": memory})
    del samples[:-48]

active = next((item for item in snapshot["projects"] if item["slug"] == snapshot["current"]), None)
history = st.session_state.setdefault("axis_history", [])
last_interpretation = st.session_state.get("axis_nlu_state", {}).get("last")

top = st.columns([3.6, 3.3, 5.1])
top[0].markdown('<div class="axis-topbrand"><span class="axis-led"></span><b>A X I S</b></div>', unsafe_allow_html=True)
project_badge = f"{active['name'].upper()} · {active['mk']} · {active['hours']:g} H" if active else "PERSONAL WORKSPACE"
top[1].markdown(f'<div class="axis-project-badge">{html.escape(project_badge)}</div>', unsafe_allow_html=True)
top[2].markdown(f'<div class="axis-topright"><span>{now:%H:%M}</span><span>⌖</span><span>⌄</span><span>⛶</span><span>×</span></div>', unsafe_allow_html=True)

with st.container(border=True):
    command_row = st.columns([0.55, 7.2, 1.05, 1.05])
    command_row[0].markdown('<div class="axis-command-orb"><span></span></div>', unsafe_allow_html=True)
    with command_row[1]:
        with st.form("axis-command", clear_on_submit=True):
            command = st.text_input("Ask AXIS", value=st.session_state.pop("axis_prefill", ""), placeholder='Ask AXIS anything…   try: “make me a pdf”   ·   “graph sin(x)”   ·   “research mqtt”', label_visibility="collapsed")
            submit_command = st.form_submit_button("Run", type="primary", width='stretch')
    with command_row[2]:
        audio = st.audio_input("Talk", sample_rate=16000, label_visibility="collapsed")
        if audio:
            try:
                st.session_state.axis_prefill = transcribe(audio)
                st.rerun()
            except Exception as exc:
                st.error(f"Voice input unavailable: {exc}")
    with command_row[3]:
        latest = st.session_state.get("axis_last_answer", history[-1]["text"] if history else "")
        if st.button("Speak", key="axis-speak", width='stretch', disabled=not latest):
            speak(latest)
if submit_command and command.strip():
    issue(command.strip(), workspace)

page = st.radio(
    "AXIS views",
    ["Dashboard", "Tasks", "Projects", "Lab", "System"],
    horizontal=True,
    label_visibility="collapsed",
    key="axis_page",
)

if page == "Dashboard":
    system, core, understanding, projects_col = st.columns([1.6, 1.32, 1.0, 1.58], gap="small")
    with system:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">SYSTEM <span>01</span></div>', unsafe_allow_html=True)
            st.markdown('<div class="axis-gauges">' + gauge_svg("CPU", cpu) + gauge_svg("MEM", memory) + gauge_svg("DISK", disk) + '</div>', unsafe_allow_html=True)
            st.markdown('<div class="axis-legend"><b>● CPU</b><span>● MEM</span></div>', unsafe_allow_html=True)
            st.line_chart({"CPU": [item["CPU"] for item in samples], "MEM": [item["MEM"] for item in samples]}, height=125, width='stretch')
            net_labels = st.columns(2)
            net_labels[0].caption(f"↑ {upload:,} B/s")
            net_labels[1].caption(f"↓ {download:,} B/s")
            if battery is not None:
                st.caption(f"⚡ {battery.percent:.0f}%" + (" · charging" if battery.power_plugged else ""))

    with core:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">AXIS CORE</div>', unsafe_allow_html=True)
            st.markdown(orb_svg(), unsafe_allow_html=True)
            st.markdown('<div class="axis-core-label">STANDING BY</div>', unsafe_allow_html=True)

    with understanding:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">UNDERSTANDING <span>05</span></div>', unsafe_allow_html=True)
            if last_interpretation:
                confidence = last_interpretation.get("confidence", 0)
                decision = last_interpretation.get("decision", "waiting").upper()
                phrase = html.escape(last_interpretation.get("phrase", ""))
                intent_command = html.escape(last_interpretation.get("command") or "needs a detail")
                st.markdown(f'<div class="axis-understanding"><div class="axis-gauge-small">{confidence:.0%}</div><b>{html.escape(decision)}</b><p>{phrase}</p><code>{intent_command}</code></div>', unsafe_allow_html=True)
            else:
                st.markdown('<div class="axis-understanding"><div class="axis-nlu-gauge"><span>ASK</span><b>—</b><span>AUTO</span></div><strong>WAITING</strong><p>Say it your way. When I\'m unsure I\'ll ask, and learn from your answer.</p></div>', unsafe_allow_html=True)
            st.markdown(f'<div class="axis-learned">{learned_count} phrasings learned</div>', unsafe_allow_html=True)

    with projects_col:
        with st.container(border=True):
            st.markdown(f'<div class="axis-panel-title">PROJECTS <span>{len(snapshot["projects"]):02d}</span></div>', unsafe_allow_html=True)
            if active:
                st.markdown(f'<div class="axis-active-project"><i></i><b>{html.escape(active["name"])}</b><span>{active["hours"]:g}h</span></div>', unsafe_allow_html=True)
                stats = st.columns(3)
                hours_value = f"{active['hours']:g}"
                stats[0].metric("HOURS", hours_value)
                stats[1].metric("FILES", snapshot["file_count"])
                stats[2].metric("PARTS", active["components"])
                st.caption(f'{active["name"]} · {active["mk"]}')
            elif snapshot["projects"]:
                st.dataframe([{"Project": item["name"], "Parts": item["components"], "Hours": item["hours"]} for item in snapshot["projects"]], hide_index=True, width='stretch', height=135)
            else:
                st.caption("No projects yet. Try `project create Gimbal`.")
            total_hours = sum(item["hours"] for item in snapshot["projects"])
            st.markdown(f'<div class="axis-activity-heading"><span>ACTIVITY · 12 WEEKS</span><b>Σ {total_hours:g} h · {len(snapshot["projects"])} projects</b></div>', unsafe_allow_html=True)
            st.markdown(heatmap_html(snapshot.get("heatmap", {})), unsafe_allow_html=True)

    function_lab, console_col, sandbox_col = st.columns([1.6, 2.3, 1.58], gap="small")
    with function_lab:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">FUNCTION LAB <span>02</span></div>', unsafe_allow_html=True)
            preview = st.session_state.get("axis_plot_preview", "")
            if preview and Path(preview).is_file():
                st.image(preview, width='stretch')
            else:
                points = [(-10 + 20 * index / 80) for index in range(81)]
                st.line_chart({"sin(x)": [math.sin(value) for value in points], "x²/10 − 2": [value * value / 10 - 2 for value in points]}, height=310, width='stretch')
            with st.form("axis-plot"):
                expression = st.text_input("f(x)", value="sin(x), x^2/10 - 2", label_visibility="collapsed")
                bounds = st.columns(2)
                lower = bounds[0].number_input("From", value=-10.0)
                upper = bounds[1].number_input("To", value=10.0)
                plot_function = st.form_submit_button("Plot function", width='stretch')
            if plot_function:
                issue(f"graph {expression} from {lower} to {upper}", workspace)

    with console_col:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">CONSOLE <span>06</span></div>', unsafe_allow_html=True)
            if history:
                with st.container(height=440, border=False):
                    for item in history[-12:]:
                        with st.chat_message(item["role"]):
                            st.markdown(item["text"])
            else:
                commands = ["project", "new", "create", "make", "find", "nlu", "calc", "solve", "diff", "integrate", "simplify", "graph", "plot", "bar", "search", "summarize", "research", "remember", "weather"]
                st.markdown('<div class="axis-command-list">' + ''.join(f'<span>– {name}</span>' for name in commands) + '</div>', unsafe_allow_html=True)

    with sandbox_col:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">SANDBOX <span>04</span></div>', unsafe_allow_html=True)
            st.markdown('<div class="axis-physics">y(t) = y₀ + v·t + ½ g t²<br>g = 1500 px/s²</div>', unsafe_allow_html=True)
            files = snapshot["files"]
            if files:
                for path in files[:8]:
                    file_path = Path(path)
                    if file_path.is_file():
                        st.download_button(file_path.name, file_path.read_bytes(), file_name=file_path.name, key=f"download-{file_path}", width='stretch')
            else:
                st.markdown('<div class="axis-sandbox-empty"><b>No files in this project yet.</b><span>new py · new pdf · new md</span></div>', unsafe_allow_html=True)
            st.markdown('<div class="axis-bin">BIN</div>', unsafe_allow_html=True)

elif page == "Tasks":
    st.title("Tasks")
    counts = snapshot["todos"]["counts"]
    st.caption(f"{counts['open']} open · {counts['overdue']} overdue · {counts['done_today']} completed today")
    with st.form("add-task", clear_on_submit=True):
        new_task = st.text_input("Add a task", placeholder="Order servos due Friday !high")
        add_task = st.form_submit_button("Add task", type="primary")
    if add_task and new_task.strip():
        issue(f"todo {new_task.strip()}", workspace)
    mode = st.radio("Show", ["Open", "Completed"], horizontal=True)
    task_items = snapshot["todos"]["open"] if mode == "Open" else snapshot["todos"]["done"]
    if task_items:
        with st.container(border=True):
            for task in task_items:
                cols = st.columns([0.5, 6, 2, 1])
                checked = cols[0].checkbox("Done", value=task["done"], key=f"task-{task['id']}", label_visibility="collapsed")
                cols[1].write(task["text"])
                cols[2].caption(" · ".join(value for value in (task["project"] or "Inbox", task["due_label"]) if value))
                if checked != task["done"]:
                    issue(f"todo {'done' if checked else 'undone'} {task['id']}", workspace)
                if cols[3].button("Remove", key=f"remove-task-{task['id']}"):
                    issue(f"todo rm {task['id']}", workspace)
    else:
        st.info("Nothing here yet. Add a task above or use todo <task> due Friday in the command bar.")
    with st.expander("Recent conversation"):
        for item in history[-6:]:
            with st.chat_message(item["role"]):
                st.markdown(item["text"])

elif page == "Projects":
    st.title("Projects")
    left, right = st.columns([1, 2.2])
    with left:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">PROJECT LIST</div>', unsafe_allow_html=True)
            for project in snapshot["projects"]:
                if st.button(f"{project['name']} · {project['mk']} · {project['hours']:g}h", key=f"open-{project['slug']}", width="stretch"):
                    issue(f"project open {project['number']}", workspace)
            if not snapshot["projects"]:
                st.caption("No projects yet.")
            with st.form("create-project", clear_on_submit=True):
                name = st.text_input("New project", placeholder="Project name")
                create = st.form_submit_button("＋ New project")
            if create and name.strip():
                issue(f"project create {name.strip()}", workspace)
    with right:
        with st.container(border=True):
            if active:
                st.subheader(active["name"])
                st.caption(active["description"] or f"{active['mk']} · started {active['created']}")
                stats = st.columns(3)
                stats[0].metric("Hours", f"{active['hours']:g}")
                stats[1].metric("Files", snapshot["file_count"])
                stats[2].metric("Parts", active["components"])
                if active["component_names"]:
                    st.markdown("".join(f'<span class="axis-chip">{html.escape(item)}</span>' for item in active["component_names"]), unsafe_allow_html=True)
                st.markdown('<div class="axis-activity-heading"><span>ACTIVITY · 12 WEEKS</span></div>', unsafe_allow_html=True)
                st.markdown(heatmap_html(snapshot["heatmap"]), unsafe_allow_html=True)
                st.markdown("#### Files")
                if snapshot["files"]:
                    for file_path in snapshot["files"]:
                        file_path = Path(file_path)
                        if file_path.is_file():
                            st.download_button(file_path.name, file_path.read_bytes(), file_name=file_path.name, key=f"project-file-{file_path}", width="stretch")
                else:
                    st.caption("Create files with new py, new pdf, or new md.")
            else:
                st.caption("Create a project to see its details, activity, and files here.")
    if snapshot["recent"]:
        st.markdown("#### Recent activity")
        for stamp, project_name, hours, note in snapshot["recent"]:
            st.caption(f"{stamp} · {project_name} · {note}" + (f" · {hours:g}h" if hours else ""))

elif page == "Lab":
    st.title("Lab")
    st.caption("Plot functions, calculate expressions, and use AXIS algebra tools.")
    lab, calculator = st.columns([1.5, 1])
    with lab:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">FUNCTION PLOTTER</div>', unsafe_allow_html=True)
            preview = st.session_state.get("axis_plot_preview", "")
            if preview and Path(preview).is_file():
                st.image(preview, width="stretch")
            else:
                points = [-10 + index / 4 for index in range(81)]
                st.line_chart({"sin(x)": [math.sin(value) for value in points], "x²/10 − 2": [value * value / 10 - 2 for value in points]}, height=340, width="stretch")
            with st.form("lab-plot"):
                expression = st.text_input("Functions", value="sin(x), x^2/10 - 2")
                limits = st.columns(2)
                lower = limits[0].number_input("From", value=-10.0)
                upper = limits[1].number_input("To", value=10.0)
                plot_now = st.form_submit_button("Plot function", type="primary", width="stretch")
            if plot_now:
                issue(f"graph {expression} from {lower} to {upper}", workspace)
    with calculator:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">CALCULATOR</div>', unsafe_allow_html=True)
            with st.form("calculate"):
                expression = st.text_input("Expression", placeholder="e.g. 12 times 8")
                calculate = st.form_submit_button("Calculate")
            if calculate and expression.strip():
                issue(f"calc {expression.strip()}", workspace)
            st.markdown('<div class="axis-panel-title">ALGEBRA</div>', unsafe_allow_html=True)
            for label, command_text in (("Solve equation", "solve "), ("Differentiate", "diff "), ("Integrate", "integrate "), ("Simplify", "simplify ")):
                if st.button(label, key=f"lab-{label}", width="stretch"):
                    st.session_state.axis_prefill = command_text
                    st.rerun()
        with st.expander("Recent lab commands", expanded=True):
            for item in history[-6:]:
                with st.chat_message(item["role"]):
                    st.markdown(item["text"])

else:
    st.title("System")
    st.caption("Live metrics from the Streamlit host. Browser permissions do not expose visitor device sensors.")
    metrics = st.columns(3)
    metrics[0].metric("Processor", f"{cpu:.0f}%")
    metrics[1].metric("Memory", f"{memory:.0f}%")
    metrics[2].metric("Disk", f"{disk:.0f}%")
    st.progress(min(max(disk / 100, 0), 1))
    st.line_chart({"CPU": [item["CPU"] for item in samples], "Memory": [item["MEM"] for item in samples]}, height=320, width="stretch")
    details = [f"↑ {upload / 1024:.1f} KB/s", f"↓ {download / 1024:.1f} KB/s"]
    if battery is not None:
        details.append(f"Battery {battery.percent:.0f}%" + (" · charging" if battery.power_plugged else ""))
    st.caption(" · ".join(details))
    st.caption(f"NLU: {learned_count} learned phrasings")

st.caption("Hosted sessions are isolated. Browser AXIS can manage its session workspace; operating system controls are unavailable.")
