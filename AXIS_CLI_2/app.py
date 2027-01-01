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
STATE_ROOT = ROOT / ".axis_state"
STATE_ROOT.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("AXIS_MEMORY_DB", str(STATE_ROOT / "memory.sqlite3"))
os.environ.setdefault("AXIS_NLU_DB", str(STATE_ROOT / "nlu.sqlite3"))
os.environ.setdefault("AXIS_LOG_DIR", str(STATE_ROOT / "logs"))
os.environ.setdefault("AXIS_RESEARCH_DIR", str(STATE_ROOT / "research"))
os.environ.setdefault("AXIS_GRAPH_DIR", str(STATE_ROOT / "graphs"))
os.environ.setdefault("AXIS_NO_OPEN", "1")
os.environ.setdefault("MPLCONFIGDIR", str(STATE_ROOT / "cache" / "matplotlib"))
os.environ.setdefault("XDG_CACHE_HOME", str(STATE_ROOT / "cache"))

import streamlit.components.v1 as components
from core import parser
from gui import data, tasklogic
from internet import research, web
from mathtools import graph
from memory import memory_handler
from memory.memory_handler import AXISMemory
from nlu import engine as nlu_engine
from nlu import handler as nlu_handler

st.set_page_config(page_title="AXIS", page_icon="A", layout="wide", initial_sidebar_state="expanded")

CSS = """
<style>
:root{color-scheme:dark}.stApp{background:#111214;color:#ededee}
[data-testid="stHeader"],[data-testid="stToolbar"],.stAppDeployButton{background:#111214;visibility:hidden;height:0}
[data-testid="stMainBlockContainer"]{max-width:100%;padding:1rem 1.3rem 2rem}
[data-testid="stSidebar"]{background:#151618;border-right:1px solid #292b2e}
[data-testid="stSidebar"] [data-testid="stVerticalBlock"]{gap:.4rem}
h1,h2,h3{letter-spacing:-.035em}
.axis-brand{display:flex;align-items:center;gap:12px;letter-spacing:.18em;font-weight:700;font-size:1.1rem}
.axis-dot{width:9px;height:9px;background:#eee;border-radius:50%;display:inline-block}
.axis-badge{display:inline-block;padding:6px 14px;border:1px solid #33363a;background:#191a1c;border-radius:20px;color:#a5a6a8;font-size:.65rem;letter-spacing:.1em;font-weight:700}
.axis-topline{display:flex;align-items:center;justify-content:space-between;min-height:38px;margin-bottom:12px}
.axis-muted{color:#8f9094;font-size:.78rem}.axis-eyebrow{color:#7b7c80;font-size:.68rem;letter-spacing:.1em;text-transform:uppercase}
.axis-hero{max-width:760px;margin:5vh auto 2rem;text-align:center}.axis-hero h1{font-size:2.4rem;font-weight:550;margin-bottom:.3rem}.axis-hero p{color:#929397;font-size:.98rem}
.axis-panel-title{display:flex;justify-content:space-between;color:#a5a6aa;font-size:.68rem;letter-spacing:.12em;font-weight:700;margin-bottom:12px}
.axis-ring{width:68px;height:68px;border:1px solid #3a3c40;border-radius:50%;display:grid;place-items:center;position:relative;margin:10px auto 12px}
.axis-ring:before{content:"";position:absolute;inset:8px;border:1.5px solid #5795ff;border-radius:50%}.axis-ring:after{content:"";width:6px;height:6px;background:#5795ff;border-radius:50%}
.axis-state{text-align:center;color:#5795ff;font-size:.66rem;letter-spacing:.22em;font-weight:700}
.axis-task{padding:10px 12px;border-bottom:1px solid #292b2e}.axis-task:last-child{border-bottom:0}
.axis-task-meta{color:#838489;font-size:.7rem;margin-top:3px}
.axis-chip{display:inline-block;margin:3px;padding:5px 10px;border:1px solid #34363a;border-radius:15px;color:#b9babd;font-size:.73rem}
.axis-project-row{padding:10px 12px;border-radius:6px;background:#202124;margin:5px 0;display:flex;gap:10px;align-items:center}
.axis-project-row i{width:3px;height:22px;border-radius:2px;background:#5795ff}.axis-project-row b{flex:1}
.axis-heat{display:grid;grid-template-columns:repeat(12,1fr);grid-template-rows:repeat(7,13px);gap:3px}.axis-heat i{border-radius:3px;background:#292b2e}
.axis-sandbox{min-height:150px;border-radius:7px;background:repeating-linear-gradient(90deg,transparent 0 37px,#242629 38px,#242629 39px);display:flex;align-items:center;justify-content:center;text-align:center;color:#a5a6a8}
.axis-sandbox span{display:block;color:#5795ff;font-family:ui-monospace,monospace;font-size:.7rem;margin-top:7px}
div.stButton>button{border-radius:7px}div.stButton>button[kind="primary"]{background:#5795ff;border-color:#5795ff;color:#101114}
[data-testid="stVerticalBlockBorderWrapper"]{border-color:#2c2e32;background:#17181a;border-radius:9px}
[data-testid="stVerticalBlockBorderWrapper"]>div{padding:12px 15px}
@media(max-width:850px){[data-testid="stMainBlockContainer"]{padding:.65rem}.axis-hero{margin:1.5rem auto}.axis-hero h1{font-size:1.8rem}}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_resource
def runtime_lock():
    return threading.RLock()


LOCK = runtime_lock()
BLOCKED = {"open", "close", "desktop", "mute", "unmute", "volume", "increase", "decrease", "exit"}


def session_workspace():
    if "axis_workspace_id" not in st.session_state:
        st.session_state.axis_workspace_id = uuid.uuid4().hex
    path = STATE_ROOT / "sessions" / st.session_state.axis_workspace_id
    path.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def runtime_scope(path):
    values = {
        "AXIS_PROJECTS_DIR": str(path / "projects"),
        "AXIS_MEMORY_DB": str(path / "memory.sqlite3"),
        "AXIS_NLU_DB": str(path / "nlu.sqlite3"),
        "AXIS_RESEARCH_DIR": str(path / "research"),
        "AXIS_GRAPH_DIR": str(path / "graphs"),
        "AXIS_LOG_DIR": str(path / "logs"),
        "AXIS_NO_OPEN": "1",
        "AXIS_WEB_MODE": "1",
        "MPLCONFIGDIR": str(path / "cache" / "matplotlib"),
        "XDG_CACHE_HOME": str(path / "cache"),
    }
    with LOCK:
        old_env = {key: os.environ.get(key) for key in values}
        old_dispatch, old_state, old_memory = parser._dispatch, nlu_handler._state, memory_handler.mem
        old_graph, old_research = graph.GRAPH_DIR, research.RESEARCH_DIR
        for key, value in values.items():
            os.environ[key] = value
        (path / "cache" / "matplotlib").mkdir(parents=True, exist_ok=True)
        (path / "cache").mkdir(parents=True, exist_ok=True)
        graph.GRAPH_DIR = values["AXIS_GRAPH_DIR"]
        research.RESEARCH_DIR = values["AXIS_RESEARCH_DIR"]
        memory_handler.mem = AXISMemory(values["AXIS_MEMORY_DB"])
        nlu_engine.reset_engine()
        nlu_handler._state = st.session_state.get("axis_nlu_state", {"pending": None, "last_auto": None, "last": None})

        def safe_dispatch(raw):
            words = raw.strip().lower().split()
            if not words:
                return parser.UNKNOWN
            if words[0] in BLOCKED:
                return "That control is only available in the native desktop app."
            if words[0] == "summarize":
                return "Direct URL fetching is disabled in the hosted app. Use web search or topic research."
            if words[0] == "research":
                return safe_research(raw)
            if words[0] == "project" and len(words) > 1 and words[1] == "folder":
                return "Project folders are available through the Projects view in the browser."
            return old_dispatch(raw)

        parser._dispatch = safe_dispatch
        try:
            yield
        finally:
            st.session_state.axis_nlu_state = nlu_handler._state
            nlu_handler._state = old_state
            parser._dispatch = old_dispatch
            memory_handler.mem.close()
            memory_handler.mem = old_memory
            graph.GRAPH_DIR, research.RESEARCH_DIR = old_graph, old_research
            nlu_engine.reset_engine()
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def safe_research(raw):
    arg = raw.strip().partition(" ")[2].strip()
    if not arg:
        return "Usage: research <topic> | research list | research find <text> | research show <name>"
    sub, _, rest = arg.partition(" ")
    if sub.lower() == "list" and not rest:
        return research.list_reports()
    if sub.lower() == "find":
        return research.find_reports(rest.strip())
    if sub.lower() == "show":
        return research.show_report(rest.strip())
    entries = web.web_search(arg)
    if not entries:
        return f"No search results found for '{arg}'."
    entries = [{**item, "summary": item["snippet"] or "No search snippet was provided.", "ok": bool(item["snippet"])} for item in entries]
    Path(research.RESEARCH_DIR).mkdir(parents=True, exist_ok=True)
    base = os.path.join(research.RESEARCH_DIR, f"{research.slugify(arg)}-{datetime.now():%Y%m%d}")
    report_path = research._unique_path(base)
    Path(report_path).write_text(research.build_report(arg, entries), encoding="utf-8")
    return f"Research on '{arg}' saved to {Path(report_path).name} ({len(entries)} search snippets)."


def run_command(command, path):
    with runtime_scope(path):
        try:
            result = str(parser.handle_input(command))
            graph_dir = Path(os.environ["AXIS_GRAPH_DIR"])
            words = command.strip().lower().split()
            image = None
            if words and words[0] in {"graph", "plot", "bar"} and graph_dir.exists():
                files = sorted(graph_dir.glob("*.png"), key=lambda item: item.stat().st_mtime)
                image = files[-1] if files else None
            return result, image
        except Exception as exc:
            return f"AXIS error: {type(exc).__name__}: {exc}", None


def issue(command, path):
    history = st.session_state.setdefault("axis_history", [])
    history.append({"role": "user", "text": command})
    with st.spinner("Working…"):
        result, image = run_command(command, path)
    history.append({"role": "assistant", "text": result, "image": str(image) if image else None})
    st.session_state.axis_last_answer = result
    st.rerun()


def transcribe(audio):
    import speech_recognition as sr
    recognizer = sr.Recognizer()
    with sr.AudioFile(audio) as source:
        return recognizer.recognize_google(recognizer.record(source))


def speak(text):
    payload = json.dumps(text).replace("</", "<\\/")
    components.html(f"""<script>
    const synth=window.parent.speechSynthesis;
    if(synth){{synth.cancel();const u=new SpeechSynthesisUtterance({payload});
    const vs=synth.getVoices();u.voice=vs.find(v=>/^en-GB/i.test(v.lang))||vs.find(v=>/^en/i.test(v.lang))||null;
    u.rate=.94;u.pitch=.96;synth.speak(u);}}
    </script>""", height=0)


def heatmap(counts):
    values = [v for _, v in sorted(counts.items())][-84:]
    values = [0] * (84 - len(values)) + values
    peak = max(values + [1])
    cells = []
    for value in values:
        shade = f"rgba(87,149,255,{0.25 + .75 * value / peak:.2f})" if value else "#292b2e"
        cells.append(f'<i style="background:{shade}" title="{value} actions"></i>')
    return '<div class="axis-heat">' + ''.join(cells) + '</div>'


def show_history(limit=6):
    history = st.session_state.get("axis_history", [])
    for item in history[-limit:]:
        with st.chat_message(item["role"]):
            st.markdown(item["text"])
            image = item.get("image")
            if image and Path(image).is_file():
                st.image(image, width='stretch')


def navigate(page_name):
    st.session_state.axis_page = page_name


path = session_workspace()
with runtime_scope(path):
    snapshot = data.snapshot()
    learned, corrections = nlu_engine.get_engine().store.counts()

current = next((project for project in snapshot["projects"] if project["slug"] == snapshot["current"]), None)
now = datetime.now()

with st.sidebar:
    st.markdown('<div class="axis-brand"><span class="axis-dot"></span> A X I S</div>', unsafe_allow_html=True)
    st.caption("PERSONAL WORKSPACE")
    st.divider()
    pages = ["Home", "Tasks", "Projects", "Lab", "System"]
    selected_page = st.session_state.get("axis_page", "Home")
    page = st.radio("AXIS views", pages, index=pages.index(selected_page) if selected_page in pages else 0, key="axis_page", label_visibility="collapsed")
    st.divider()
    st.caption("Session files stay in this browser workspace.")

head = st.columns([2.4, 4.2, 2])
head[0].markdown('<div class="axis-brand"><span class="axis-dot"></span> A X I S</div>', unsafe_allow_html=True)
badge = f"{current['name'].upper()} · {current['mk']} · {current['hours']:g} H" if current else "PERSONAL WORKSPACE"
head[1].markdown(f'<div class="axis-badge">{html.escape(badge)}</div>', unsafe_allow_html=True)
head[2].markdown(f'<div style="text-align:right;color:#9a9b9f">{now:%H:%M} &nbsp; ⌖ &nbsp; ⌄ &nbsp; ⛶</div>', unsafe_allow_html=True)

with st.container(border=True):
    command_columns = st.columns([8, 1.1, 1.1])
    with command_columns[0]:
        with st.form("axis-command", clear_on_submit=True):
            user_command = st.text_input("Command", value=st.session_state.pop("axis_prefill", ""), placeholder='Ask AXIS anything…   try “project create Gimbal” · “graph sin(x)” · “todo order servos due friday”', label_visibility="collapsed")
            submitted = st.form_submit_button("Run", type="primary", width='stretch')
    with command_columns[1]:
        recording = st.audio_input("Talk", sample_rate=16000, label_visibility="collapsed")
        audio_id = hash(recording.getvalue()) if recording else None
        if recording and audio_id != st.session_state.get("axis_audio_processed"):
            try:
                st.session_state.axis_audio_processed = audio_id
                st.session_state.axis_prefill = transcribe(recording)
                st.rerun()
            except Exception as exc:
                st.error(f"Voice input unavailable: {exc}")
    with command_columns[2]:
        latest = st.session_state.get("axis_last_answer", "")
        if st.button("Speak", key="speak-answer", width='stretch', disabled=not latest):
            speak(latest)
if submitted and user_command.strip():
    issue(user_command.strip(), path)

if page == "Home":
    greeting = tasklogic.greeting(now.hour, "")
    st.markdown(f'<div class="axis-hero"><h1>{html.escape(greeting)}</h1><p>{html.escape(tasklogic.summary(snapshot["todos"], snapshot["current_name"]))}</p></div>', unsafe_allow_html=True)
    glance, status = st.columns([1.55, 1])
    with glance:
        with st.container(border=True):
            heading = st.columns([3, 1])
            heading[0].subheader("Today")
            heading[1].button("All tasks", key="home-all-tasks", on_click=navigate, args=("Tasks",))
            due = [task for task in snapshot["todos"]["open"] if task["urgency"] in {"overdue", "today"}]
            tasks = (due or snapshot["todos"]["open"])[:4]
            if tasks:
                for task in tasks:
                    cols = st.columns([.5, 5, 1.5])
                    checked = cols[0].checkbox("Done", value=False, key=f"home-task-{task['id']}", label_visibility="collapsed")
                    cols[1].write(task["text"])
                    cols[2].caption(task["due_label"] or task["project"] or "Anytime")
                    if checked:
                        issue(f"todo done {task['id']}", path)
            else:
                st.caption("Nothing due. Tell me what’s next.")
    with status:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">AXIS CORE</div>', unsafe_allow_html=True)
            st.markdown('<div class="axis-ring"></div><div class="axis-state">STANDING BY</div>', unsafe_allow_html=True)
            st.write("")
            stats = st.columns(3)
            stats[0].metric("OPEN", snapshot["todos"]["counts"]["open"])
            stats[1].metric("PROJECTS", len(snapshot["projects"]))
            stats[2].metric("FILES", snapshot["file_count"])
    suggestions = st.columns(4)
    for col, (label, value) in zip(suggestions, (("New project", "project create "), ("Add a task", "todo "), ("Plot a function", "graph sin(x), cos(x)"), ("Research a topic", "research "))):
        if col.button(label, key=f"home-{label}", width='stretch'):
            st.session_state.axis_prefill = value
            st.rerun()
    if st.session_state.get("axis_history"):
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">RECENT CONVERSATION</div>', unsafe_allow_html=True)
            show_history(4)

elif page == "Tasks":
    st.title("Tasks")
    counts = snapshot["todos"]["counts"]
    st.caption(f"{counts['open']} open · {counts['overdue']} overdue · {counts['done_today']} completed today")
    with st.form("add-task", clear_on_submit=True):
        new_task = st.text_input("Add a task", placeholder="Order servos due Friday !high")
        add_task = st.form_submit_button("Add task", type="primary")
    if add_task and new_task.strip():
        issue(f"todo {new_task.strip()}", path)
    mode = st.radio("Show", ["Open", "Completed"], horizontal=True)
    task_items = snapshot["todos"]["open"] if mode == "Open" else snapshot["todos"]["done"]
    groups = tasklogic.group_open(task_items) if mode == "Open" else [("Completed", task_items)]
    for group_name, items in groups:
        with st.container(border=True):
            st.markdown(f'<div class="axis-panel-title">{html.escape(group_name.upper())} <span>{len(items)}</span></div>', unsafe_allow_html=True)
            for task in items:
                cols = st.columns([.5, 6, 1.8, 1])
                done = cols[0].checkbox("Done", value=task["done"], key=f"task-{task['id']}", label_visibility="collapsed")
                cols[1].write(task["text"])
                meta = " · ".join(x for x in (task["project"] or "Inbox", task["due_label"], ("High priority" if task["priority"] == 1 else "")) if x)
                cols[2].caption(meta)
                if done != task["done"]:
                    issue(f"todo {'done' if done else 'undone'} {task['id']}", path)
                if cols[3].button("Remove", key=f"remove-task-{task['id']}"):
                    issue(f"todo rm {task['id']}", path)
    if not task_items:
        st.info("Nothing here yet. Add a task above or use todo <task> due Friday in the command bar.")
    with st.expander("Recent conversation"):
        show_history(5)

elif page == "Projects":
    st.title("Projects")
    left, right = st.columns([1, 2.3])
    with left:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">PROJECT LIST</div>', unsafe_allow_html=True)
            if snapshot["projects"]:
                for project in snapshot["projects"]:
                    if st.button(f"{project['name']}  ·  {project['mk']}  ·  {project['hours']:g}h", key=f"open-project-{project['slug']}", width='stretch'):
                        issue(f"project open {project['number']}", path)
            else:
                st.caption("No projects yet.")
            with st.form("create-project", clear_on_submit=True):
                project_name = st.text_input("New project", placeholder="Project name")
                create = st.form_submit_button("＋ New project")
            if create and project_name.strip():
                issue(f"project create {project_name.strip()}", path)
    with right:
        with st.container(border=True):
            if current:
                st.subheader(current["name"])
                st.caption(current["description"] or f"{current['mk']} · started {current['created']}")
                stats = st.columns(3)
                stats[0].metric("Hours", f"{current['hours']:g}")
                stats[1].metric("Files", snapshot["file_count"])
                stats[2].metric("Parts", current["components"])
                if current["component_names"]:
                    st.markdown("".join(f'<span class="axis-chip">{html.escape(item)}</span>' for item in current["component_names"]), unsafe_allow_html=True)
                st.markdown('<div class="axis-panel-title">ACTIVITY · 12 WEEKS</div>', unsafe_allow_html=True)
                st.markdown(heatmap(snapshot["heatmap"]), unsafe_allow_html=True)
                st.markdown("#### Files")
                if snapshot["files"]:
                    for item in snapshot["files"]:
                        file_path = Path(item)
                        if file_path.is_file():
                            st.download_button(file_path.name, file_path.read_bytes(), file_name=file_path.name, key=f"project-download-{file_path}")
                else:
                    st.caption("Create files with new py, new pdf, or new folder images.")
            else:
                st.caption("Create a project to see its details, activity, and files here.")
    st.markdown("#### Recent activity")
    if snapshot["recent"]:
        for stamp, project_name, hours, note in snapshot["recent"]:
            st.caption(f"{stamp} · {project_name} · {note}" + (f" · {hours:g}h" if hours else ""))

elif page == "Lab":
    st.title("Lab")
    st.caption("Plot functions, calculate expressions, and use AXIS’s algebra tools.")
    lab, conversation = st.columns([1.55, 1])
    with lab:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">FUNCTION PLOTTER</div>', unsafe_allow_html=True)
            with st.form("plot-function"):
                expression = st.text_input("f(x)", value="sin(x), x^2/10 - 2")
                bounds = st.columns(2)
                low = bounds[0].number_input("From", value=-10.0)
                high = bounds[1].number_input("To", value=10.0)
                plot_now = st.form_submit_button("Plot function", type="primary", width='stretch')
            if plot_now:
                issue(f"graph {expression} from {low} to {high}", path)
            image = next((item.get("image") for item in reversed(st.session_state.get("axis_history", [])) if item.get("image") and Path(item["image"]).is_file()), None)
            if image:
                st.image(image, width='stretch')
            else:
                xs = [-10 + index / 4 for index in range(81)]
                st.line_chart({"sin(x)": [math.sin(value) for value in xs], "x²/10 − 2": [value * value / 10 - 2 for value in xs]}, height=300, width='stretch')
    with conversation:
        with st.container(border=True):
            st.markdown('<div class="axis-panel-title">CALCULATOR</div>', unsafe_allow_html=True)
            with st.form("calculate"):
                expression = st.text_input("Expression", placeholder="e.g. 12 times 8")
                calculate = st.form_submit_button("Calculate")
            if calculate and expression.strip():
                issue(f"calc {expression.strip()}", path)
            st.markdown('<div class="axis-panel-title">ALGEBRA</div>', unsafe_allow_html=True)
            for label, command in (("Solve equation", "solve "), ("Differentiate", "diff "), ("Integrate", "integrate "), ("Simplify", "simplify ")):
                if st.button(label, key=f"lab-{label}", width='stretch'):
                    st.session_state.axis_prefill = command
                    st.rerun()
        with st.expander("Recent lab commands", expanded=True):
            show_history(6)

else:
    st.title("System")
    st.caption("System metrics from the Streamlit host. Browsers cannot read visitor computer sensors.")
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=0.1)
        mem = psutil.virtual_memory().percent
        disk = psutil.disk_usage("/").percent
        counters = psutil.net_io_counters()
        previous = st.session_state.get("axis_net_sample")
        t = datetime.now().timestamp()
        up = down = 0.0
        if previous:
            elapsed = max(t - previous[0], 0.01)
            up = max(0, (counters.bytes_sent - previous[1]) / elapsed)
            down = max(0, (counters.bytes_recv - previous[2]) / elapsed)
        st.session_state.axis_net_sample = (t, counters.bytes_sent, counters.bytes_recv)
        battery = psutil.sensors_battery()
    except Exception:
        cpu = mem = disk = up = down = 0
        battery = None
    metrics = st.columns(3)
    metrics[0].metric("Processor", f"{cpu:.0f}%")
    metrics[1].metric("Memory", f"{mem:.0f}%")
    metrics[2].metric("Disk", f"{disk:.0f}%")
    st.progress(min(max(disk / 100, 0), 1))
    samples = st.session_state.setdefault("axis_system_history", [])
    samples.append({"time": now.strftime("%H:%M:%S"), "CPU": cpu, "Memory": mem})
    del samples[:-60]
    st.line_chart(samples, x="time", y=["CPU", "Memory"], height=300, width='stretch')
    bits = [f"↑ {up / 1024:.1f} KB/s", f"↓ {down / 1024:.1f} KB/s"]
    if battery is not None:
        bits.append(f"Battery {battery.percent:.0f}%" + (" · charging" if battery.power_plugged else ""))
    st.caption("   ·   ".join(bits))
    st.markdown(f"NLU: {learned} learned phrasings · {corrections} corrections")
