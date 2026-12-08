# Kiwi Care Log

Kiwi Care Log is a browser-based agent for dog owners. It turns a short owner note into an editable observation, asks for approval before changing the timeline, answers questions about the confirmed timeline, and composes an English handoff for a vet.

**Cloud Run:** Pending deployment. Update this line and `submission.json` with the verified service URL before submission.

## Try three tasks

Open the app in a fresh browser profile. Run the tasks in order on the same timeline. Each quoted line is a separate entry in the main observation box. To save an entry, click **Preview record**, review the draft, and click **Confirm and save**.

| Task | Exact steps | Expected result |
| --- | --- | --- |
| Record a change across days | Save `Kiwi vomited once yesterday.` Then enter `Kiwi did not vomit today.` and preview before confirming. | During the preview, yesterday's vomiting is the only saved record. After confirmation, today's **No vomiting** entry appears as a second record alongside yesterday's episode. |
| Correct the right record | Save `Kiwi had diarrhea once yesterday.` Then save `Kiwi ate normally today.` Enter `Actually, Kiwi had diarrhea twice yesterday, not once.` and click **Preview record**. Check the selected record and confirm. Then preview and confirm `Actually, the diarrhea happened today.` | **Draft prepared with Vertex AI Gemini** appears with Vertex AI configured. The draft selects yesterday's diarrhea. Confirming changes its count from one to two. The follow-up moves that same record to today and carries over the confirmed count of two. The timeline and handoff display the corrected observation under today's date. The appetite note remains and the total stays at four. |
| Preserve an unknown time | Save `Kiwi vomited a wipe this morning, but I don't know when he swallowed it.` Then click **Generate summary**. | The timeline contains the new observation. The English handoff reports that the wipe was vomited up in the morning and that the time of swallowing is unknown. The preceding observations also appear. |

To check memory across sessions, close the tab and reopen the same URL in the same browser profile. The five confirmed entries reappear. To run the sequence from scratch, use a fresh browser profile.

## Start with an empty timeline

This release starts with a new timeline. If records from this or an earlier release are stored in the same browser at the same app address, **Clear saved records** appears below the timeline. Confirming that action deletes Kiwi Care Log records at that address, including sample records from older releases.

## Ask the timeline

Use the same input box for a question and click **Ask timeline**. After trying the three tasks above, ask `When did Kiwi last vomit?`, `How many vomiting episodes were recorded yesterday?`, or `What did I log today?`. The answer links to the records it used and leaves the timeline unchanged. Use **Preview record** for an entry or correction.

When Vertex AI is configured, Gemini translates the question into a structured date and symptom query. The app computes the answer over confirmed records. The model receives the question and local date. Without Vertex AI, a built-in search supports common English and Chinese phrases for dates, episode counts, and saved observations.

## Course concepts

| Concept | Group | Implementation |
| --- | --- | --- |
| Structured output | Tools and Harnesses | [carelog/models.py](carelog/models.py) defines the observation and strict model response schemas. [carelog/vertex.py](carelog/vertex.py) requests structured JSON from Vertex AI Gemini. [carelog/agent.py](carelog/agent.py) builds and checks the proposal. |
| Human-in-the-loop approval | Tools and Harnesses | [web/app.mjs](web/app.mjs) previews an editable draft, selects a matching record for a correction, and writes to the timeline on confirmation. |
| Memory across sessions | Memory and Context | [web/app.mjs](web/app.mjs) saves and reloads confirmed records in browser storage. The timeline persists in the same browser profile and origin. |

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

Open [the local app](http://127.0.0.1:8080). The default model is `gemini-3.5-flash-lite`, overridable with `VERTEX_GEMINI_MODEL`. If you start the app without a Cloud project, you can still use the built-in parser. All observations and corrections use Vertex AI when configured. The draft labels whether it came from Gemini or the built-in parser.

Run the deterministic evaluations and storage tests:

```bash
python -m unittest discover -s tests -v
node --test tests/*.test.mjs
```

After configuring credentials, run the suite with real Vertex AI tests enabled for corrections and timeline questions:

```bash
KIWI_LIVE_VERTEX=1 python -m unittest discover -s tests -v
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
- **0:30–2:35** — Use the main observation box for the new observation and the correction. Have the initial yesterday records ready. Pause at the correction draft so the audience can see the old record before approval. Finish with the handoff showing the unknown ingestion time.
- **2:35–3:35** — Explain the fixed fields, confirmation, and why a new observation cannot erase yesterday's record. Refresh the page to show what was saved.
- **3:35–4:00** — Wrap up with the benefit to the owner and the path from report to handoff. Keep a completed summary open in a second tab.
