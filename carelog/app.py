from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .agent import propose
from .models import Proposal, ProposeRequest, SummaryRequest
from .summary import make_summary

WEB = Path(__file__).resolve().parent.parent / "web"
app = FastAPI(title="Kiwi Care Log")
app.mount("/assets", StaticFiles(directory=WEB), name="assets")


@app.get("/")
def home() -> FileResponse:
    return FileResponse(WEB / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/propose", response_model=Proposal)
def propose_observation(request: ProposeRequest) -> Proposal:
    return propose(request)


@app.post("/api/summary")
def summary(request: SummaryRequest) -> dict[str, str | int]:
    return {"text": make_summary(request), "input_tokens": 0, "output_tokens": 0}
