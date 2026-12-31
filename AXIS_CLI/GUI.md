# AXIS launch notes

The hosted browser entry point is `app.py`. Install `requirements.txt` and run `streamlit run app.py` to launch it locally. For Streamlit Community Cloud, select `app.py` as the app file.

The native PySide desktop interface remains available with `python axis_gui.py` after installing `requirements-desktop.txt`.

Streamlit sessions have separate workspaces under `.axis_state/sessions/`. Hosted sessions cannot control the server desktop or search outside their project workspace. Their files live on the demo server and may be removed when the hosting service restarts.
