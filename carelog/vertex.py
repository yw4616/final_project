import os
from contextlib import contextmanager
from dataclasses import dataclass
from typing import TypeVar

from pydantic import BaseModel

from .models import ModelFields


CLOUD_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
DEFAULT_MODEL = "gemini-3.5-flash-lite"

# Vertex v1 accepts the OpenAPI-style responseSchema. Validate its response
# against ModelFields again before using it to build a proposal.
FIELD_SCHEMA = {
    "action": {"type": "STRING", "enum": ["add", "correct"]},
    "symptom": {"type": "STRING"},
    "target_date_quote": {"type": "STRING", "nullable": True},
    "date_quote": {"type": "STRING", "nullable": True},
    "time_quote": {"type": "STRING", "nullable": True},
    "count": {"type": "INTEGER", "nullable": True, "minimum": 0, "maximum": 999},
    "absent": {"type": "BOOLEAN", "nullable": True},
    "detail": {"type": "STRING", "nullable": True},
    "swallowed_at_unknown": {"type": "BOOLEAN"},
}
RESPONSE_SCHEMA = {"type": "OBJECT", "properties": FIELD_SCHEMA, "required": list(FIELD_SCHEMA)}


@dataclass(frozen=True)
class VertexSettings:
    project: str
    location: str = "global"
    model: str = DEFAULT_MODEL

    @classmethod
    def configured(cls) -> "VertexSettings | None":
        project = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
        if not project:
            return None
        return cls(
            project=project,
            location=os.environ.get("GOOGLE_CLOUD_LOCATION", "").strip() or "global",
            model=os.environ.get("VERTEX_GEMINI_MODEL", "").strip() or DEFAULT_MODEL,
        )

    def url(self) -> str:
        host = "aiplatform.googleapis.com" if self.location == "global" else f"{self.location}-aiplatform.googleapis.com"
        return (
            f"https://{host}/v1/projects/{self.project}/locations/{self.location}"
            f"/publishers/google/models/{self.model}:generateContent"
        )


class VertexError(RuntimeError):
    pass


@contextmanager
def open_vertex_session():
    # Offline use is also supported, including when the auth library is absent.
    try:
        import google.auth
        from google.auth.exceptions import GoogleAuthError
        from google.auth.transport.requests import AuthorizedSession
        from requests import RequestException
    except ImportError as error:
        raise VertexError("Google Cloud authentication dependency is unavailable") from error

    try:
        credentials, _ = google.auth.default(scopes=[CLOUD_SCOPE])
        with AuthorizedSession(credentials, refresh_timeout=10) as session:
            yield session
    except (GoogleAuthError, RequestException) as error:
        raise VertexError(f"Vertex request failed ({type(error).__name__})") from error


ResultModel = TypeVar("ResultModel", bound=BaseModel)


def generate_json(note: str, instructions: str, settings: VertexSettings, schema: dict,
                  result_model: type[ResultModel]) -> tuple[ResultModel, int, int]:
    with open_vertex_session() as session:
        response = session.post(
            settings.url(),
            json={
                "systemInstruction": {"parts": [{"text": instructions}]},
                "contents": [{"role": "user", "parts": [{"text": note}]}],
                "generationConfig": {
                    "responseMimeType": "application/json",
                    "responseSchema": schema,
                    "maxOutputTokens": 1536,
                },
            },
            timeout=18,
        )
        response.raise_for_status()
        result = response.json()

    candidates = result.get("candidates") or []
    if not candidates or candidates[0].get("finishReason") not in (None, "STOP"):
        raise VertexError("Vertex did not return a complete extraction")
    parts = candidates[0].get("content", {}).get("parts", [])
    content = "".join(part.get("text", "") for part in parts if not part.get("thought"))
    fields = result_model.model_validate_json(content)
    usage = result.get("usageMetadata") or {}
    return (
        fields,
        int(usage.get("promptTokenCount") or 0),
        int(usage.get("candidatesTokenCount") or 0) + int(usage.get("thoughtsTokenCount") or 0),
    )



def extract_fields(note: str, instructions: str, settings: VertexSettings) -> tuple[ModelFields, int, int]:
    return generate_json(note, instructions, settings, RESPONSE_SCHEMA, ModelFields)
