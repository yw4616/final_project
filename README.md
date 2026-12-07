# Kiwi Care Log

Kiwi Care Log is a browser-based agent for dog owners. It turns a short owner note into an editable observation, asks for approval before changing the timeline, and composes an English handoff for a vet from approved records.

**Cloud Run:** Pending deployment. Update this line and `submission.json` with the verified service URL before submission.

## Try three tasks

Open the app. The sample buttons start separate timelines using fictional records. A fresh browser profile gives each sample its original state.

| Task | Exact steps | Expected result |
| --- | --- | --- |
| Record a change across days | Click **New observation**, then **Preview record**. Check the timeline before clicking **Confirm and save**. | Before confirmation, yesterday's one vomiting episode is the only record. After confirmation, today's **No vomiting** entry appears alongside yesterday's original record. |
| Correct the right record | Click **Correct a record** and **Preview record**. Look for **Draft prepared with Vertex AI Gemini**, check the selected record, and confirm. | With Vertex AI configured, the draft comes from Gemini. It targets yesterday's diarrhea, even though the appetite note is newer. The diarrhea count becomes two and the appetite note remains. The timeline still has two records. |
| Preserve an unknown time | Click **Unknown timing**, **Preview record**, and **Confirm and save**. Then click **Generate summary**. | The English handoff says a wipe was vomited up in the morning and that the swallowing time is unknown. |

To check memory across sessions, use **Back to my log** and save a note in the personal timeline. Close the tab and reopen the app in the same browser profile. The confirmed entry reappears.

## Course concepts

| Concept | Group | Implementation |
| --- | --- | --- |
| Structured output | Tools and Harnesses | [carelog/models.py](carelog/models.py) defines the observation and strict model response schemas. [carelog/vertex.py](carelog/vertex.py) requests structured JSON from Vertex AI Gemini. [carelog/agent.py](carelog/agent.py) builds and checks the proposal. |
| Human-in-the-loop approval | Tools and Harnesses | [web/app.js](web/app.js) previews an editable draft, selects a matching record for a correction, and writes to the timeline on confirmation. |
| Memory across sessions | Memory and Context | [web/app.js](web/app.js) saves and reloads confirmed records in browser storage. The timeline persists in the same browser profile and origin. |

The service is stateless. The browser sends the relevant confirmed timeline to the app when proposing or generating a summary. If Vertex AI is configured, Gemini receives the latest owner note for extraction. Drafts and confirmed records are kept separate. The app retains records in this browser and uses confirmed entries to generate a factual handoff.

## Run locally

Requires Python 3.12. In local JupyterLab, run the commands in a Terminal from the project root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

For Gemini, use a Google Cloud project with Vertex AI API enabled and an account allowed to call it. Use Application Default Credentials as in PawCity:

```bash
gcloud auth application-default login
export GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID
export GOOGLE_CLOUD_LOCATION=global
python -m uvicorn carelog.app:app --host 127.0.0.1 --port 8080
```

Open [the local app](http://127.0.0.1:8080). The default model is `gemini-3.5-flash-lite`, overridable with `VERTEX_GEMINI_MODEL`. If you start the app without a Cloud project, you can still use the built-in parser. The other two sample workflows use the built-in parser for reproducible grading. The **Correct a record** sample and personal notes use Vertex AI when configured. A fallback is labeled in the draft.

Run the deterministic evaluations and storage tests:

```bash
python -m unittest discover -s tests -v
node --test tests/timeline.test.mjs
```

Run one real Vertex AI correction and print token usage after configuring credentials:

```bash
KIWI_LIVE_VERTEX=1 python -m unittest discover -s tests -p test_vertex.py -v
```

This check fails if the application falls back to the parser. The built-in parser and summary use zero model tokens. A successful Vertex AI proposal reports `input_tokens` and `output_tokens` in its API response, including any thinking tokens reported by Vertex AI in the output total. To estimate cost, multiply each token count by the configured model's corresponding rate per token.

## Cloud Run with GitHub continuous deployment

Push this repo to GitHub. In Cloud Run, create a service and choose continuous deployment from a Git repository. Connect this repository using Cloud Build, select the main branch, and choose the root Dockerfile. Configure web access so graders can open the service. Set `GOOGLE_CLOUD_PROJECT` in the service environment, and `GOOGLE_CLOUD_LOCATION=global` unless you use another supported model endpoint. Use a Cloud Run service account with permission to call Vertex AI, such as the Vertex AI User role (`roles/aiplatform.user`) on the Vertex project. Cloud Run supplies the service account's credentials.

After the first successful deployment, check the service home page and `/health`. Put the real URL in this README and `submission.json`, then push the change and confirm it triggers another deployment. Re-run the three tasks against the Cloud Run URL in a fresh browser profile.

- [Google Cloud guide for continuous deployment](https://docs.cloud.google.com/run/docs/quickstarts/deploy-continuously)
- [Google Cloud guide for Cloud Run service identity](https://docs.cloud.google.com/run/docs/configuring/services/service-identity)
- [Google Cloud Vertex AI model locations](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/locations)

## Four-minute class demo

- **0:00–0:30** — Set up the problem. A first-time dog owner has fragmented notes and needs to tell a vet what changed by day.
- **0:30–2:35** — Show the new observation and correction. Pause at the draft so the audience can see yesterday's record before approval. Finish with the handoff showing the unknown ingestion time.
- **2:35–3:35** — Explain the fixed fields, confirmation, and why a new observation cannot erase yesterday's record. Refresh a personal timeline to show what was saved.
- **3:35–4:00** — Wrap up with the benefit to the owner and the path from report to handoff. Keep a completed summary open in a second tab.
