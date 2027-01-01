# AXIS

The Streamlit entry point is `app.py`. It carries the new AXIS Home, Tasks, Projects, Lab, and System views into the browser, with the shared command engine, session tasks/projects, plotting, file creation and downloads, and speech controls.

## Run locally

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

## Run the desktop app

```sh
python -m pip install -r requirements-desktop.txt
python axis_gui.py
```

## Streamlit Community Cloud

Community Cloud deploys a project from a GitHub repository. Set `app.py` as the entry point. This project does not require API keys or Streamlit secrets. Streamlit Cloud serves the page in the browser, so visitors do not install AXIS; the first visit may take a short moment while the hosted app starts.

Browser sessions have separate project, task, memory, research, and graph storage under `.axis_state/sessions/`. The System view reports host metrics on Streamlit Cloud. Browser apps cannot inspect or control a visitor's computer, so native desktop actions such as opening local apps and controlling volume stay in the desktop app.

Speech input requires browser microphone access and uses Google's speech recognition service. Speech output uses the browser's available voices.
