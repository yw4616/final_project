# Kiwi Care Log

Kiwi Care Log is a browser-based agent for dog owners. It turns a short owner note into an editable observation, asks for approval before changing the timeline, answers questions about the confirmed timeline, and composes an English handoff for a vet.

**Cloud Run:** [Open Kiwi Care Log](https://final-project-git-589247151495.us-central1.run.app) (Columbia sign-in required).

## Try three tasks

Open the app in a fresh browser profile. Run the tasks in order on the same timeline. Each quoted line is a separate entry in the main observation box. To save an entry, click **Preview record**, review the draft, and click **Confirm and save**.

| Task | Exact steps | Expected result |
| --- | --- | --- |
| Record a change across days | Save `Kiwi vomited once yesterday.` Then enter `Kiwi did not vomit today.` and preview before confirming. | During the preview, yesterday's vomiting is the only saved record. After confirmation, today's **No vomiting** entry appears as a second record alongside yesterday's episode. |
| Correct the right record | Save `Kiwi had diarrhea once yesterday.` Then save `Kiwi ate normally today.` Enter `Actually, Kiwi had diarrhea twice yesterday, not once.` and click **Preview record**. Check the selected record and confirm. Then preview and confirm `Actually, the diarrhea happened today.` | The draft selects yesterday's diarrhea. Confirming changes its count from one to two. The follow-up moves that same record to today and carries over the confirmed count of two. The timeline displays the corrected observation under today's date. The appetite note remains and the total stays at four. |
| Preserve an unknown time | Save `Kiwi vomited a wipe this morning, but I don't know when he swallowed it.` Enter `Kiwi` in **Pet’s name**, then click **Generate summary**. | The timeline contains the new observation. The English handoff reports that the wipe was vomited up in the morning and that the time of swallowing is unknown. The preceding observations also appear. |

## Course concepts

| Concept | Group | Implementation |
| --- | --- | --- |
| Structured output | Tools and Harnesses | [carelog/models.py](carelog/models.py) defines the observation and strict model response schemas. [carelog/vertex.py](carelog/vertex.py) requests structured JSON from Vertex AI Gemini. [carelog/agent.py](carelog/agent.py) builds and checks the proposal. |
| Human-in-the-loop approval | Tools and Harnesses | [web/app.mjs](web/app.mjs) previews an editable draft, selects a matching record for a correction, and writes to the timeline on confirmation. |
| Memory across sessions | Memory and Context | [web/app.mjs](web/app.mjs) saves and reloads confirmed records in browser storage. The timeline persists in the same browser profile and origin. |
