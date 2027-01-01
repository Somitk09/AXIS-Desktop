# AXIS browser demo

The Streamlit entry point is `app.py`. It brings the AXIS Home, Tasks, Projects, Lab, and System views into the browser with the shared command engine, graphing and algebra tools, session-isolated projects and files, and browser speech controls. Each visitor gets a separate temporary workspace on the app host.

## Run locally

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run app.py
```

## Publish a public link with Streamlit Community Cloud

Community Cloud builds apps from a GitHub repository. Add this project to a repository, then in [Streamlit Community Cloud](https://share.streamlit.io/) choose **Create app**, select the repository and branch, and set the main file to `app.py`. Community Cloud supplies the public app link after deployment. No API keys or Streamlit secrets are required.

The project is ready for that deployment, but it is not online until its files are uploaded to a GitHub repository and Community Cloud deploys them. Visitors open the resulting link in a browser and do not need to download AXIS. The first visit can take a short moment while the hosted app starts.

## Hosted behavior

Project, task, memory, research, and graph data are stored in the visitor's session workspace on the app host. Browser sessions are isolated. The System view reports host metrics; a browser app cannot inspect or control a visitor's computer. Desktop-only controls such as opening local apps and changing system volume are unavailable on the hosted demo.

Speech input uses browser microphone access and Google's speech recognition service. Speech output uses the browser's available voices.
