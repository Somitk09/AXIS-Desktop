# AXIS

The browser app entry point is `app.py`. It preserves the integrated AXIS dashboard and adds Dashboard, Tasks, Projects, Lab, and System views. The command console, project/file workspace, tasks, graphing, algebra, activity view, and browser speech controls run in the same Streamlit app.

## Run locally

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

Each browser visitor gets an isolated workspace on the app host. System metrics refer to that host; browser permissions do not expose a visitor's computer sensors or desktop controls. Voice input needs microphone permission and uses Google's speech recognition endpoint. Voice output uses the browser's available voices.

## Streamlit Community Cloud

Select `AXIS_CLI/app.py` as the app file in Streamlit Community Cloud for this repository. The project needs no API keys or Streamlit secrets. Community Cloud generates the public browser link after it deploys the repository revision.

## Optional native desktop app

```sh
python -m pip install -r requirements-desktop.txt
python axis_gui.py
```
