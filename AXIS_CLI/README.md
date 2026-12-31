# AXIS

Streamlit entry point: `app.py`.

The app does not require API keys or Streamlit secrets. Each browser session gets a separate temporary AXIS workspace. Hosted sessions cannot control the server's desktop, inspect its home folder, or fetch arbitrary URLs. Topic research saves search snippets without opening result pages. Browser voice input requires microphone permission and sends audio to Google's speech recognition service; speech output uses the browser's installed voices.

## Run locally

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

Open the local URL shown by Streamlit. To run the native desktop app instead, install `requirements-desktop.txt` and start it with `python axis_gui.py`.

## Deploy

Push the project to a GitHub repository, then create an app in Streamlit Community Cloud using the repository, branch, and `app.py` as the entry point. No secrets need to be added. Community Cloud hosts the app remotely; it cannot operate a visitor's local computer.
