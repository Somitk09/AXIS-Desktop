# AXIS

AXIS is a project workspace with a command console, system overview, project activity, plotter, and file sandbox. The Streamlit interface is the deployment entry point; the native PySide desktop app remains available locally.

## Streamlit app

Entry point: `app.py`.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

The browser app keeps each visitor's projects and memory in an isolated server-side session workspace. Desktop controls and arbitrary URL fetching are disabled in the hosted version. Voice input needs microphone permission and uses Google's speech recognition endpoint. Voice output uses the browser's installed speech voices.

## Native desktop app

```sh
python -m pip install -r requirements-desktop.txt
python axis_gui.py
```

## Streamlit Community Cloud

Push this folder to a GitHub repository, then create an app at [share.streamlit.io](https://share.streamlit.io) with `app.py` as the entry point. No API keys or Streamlit secrets are required.
