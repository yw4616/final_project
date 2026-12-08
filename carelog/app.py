from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from .agent import propose
from .models import Proposal, ProposeRequest, SummaryRequest
from .summary import make_summary
from .questions import TimelineAnswer, TimelineQuestion, query_timeline

WEB = Path(__file__).resolve().parent.parent / "web"
app = FastAPI(title="Kiwi Care Log")
WEB_HEADERS = {"Cache-Control": "no-cache"}
WEB_ASSETS = {
    "app.mjs": "text/javascript",
    "timeline.mjs": "text/javascript",
    "style.css": "text/css",
}


@app.get("/")
def home() -> FileResponse:
    return FileResponse(WEB / "index.html", headers=WEB_HEADERS)


@app.get("/assets/{asset}", include_in_schema=False)
def web_asset(asset: str) -> FileResponse:
    media_type = WEB_ASSETS.get(asset)
    if media_type is None:
        raise HTTPException(status_code=404)
    return FileResponse(WEB / asset, media_type=media_type, headers=WEB_HEADERS)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/propose", response_model=Proposal)
def propose_observation(request: ProposeRequest) -> Proposal:
    return propose(request)


@app.post("/api/summary")
def summary(request: SummaryRequest) -> dict[str, str | int]:
    return {"text": make_summary(request), "input_tokens": 0, "output_tokens": 0}



@app.post("/api/timeline-question", response_model=TimelineAnswer)
def timeline_question(request: TimelineQuestion) -> TimelineAnswer:
    return query_timeline(request)
