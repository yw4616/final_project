import json
import logging
import os
import re
from datetime import date, timedelta

import httpx

from .models import ModelFields, Observation, Proposal, ProposeRequest

logger = logging.getLogger(__name__)

SYMPTOMS = (
    ("dry heaving", r"dry[- ]heav\w*|retch\w*|gagg\w*"),
    ("vomiting", r"vomit\w*|threw up|throw\w* up|puk\w*"),
    ("diarrhea", r"diarrh[oea]+|loose stools?|watery stools?|soft stool"),
    ("appetite", r"appetite|ate normally|refus\w* (?:food|to eat)|wouldn.t eat"),
    ("coughing", r"cough\w*"),
    ("energy", r"energy|letharg\w*|low activity"),
    ("drinking", r"drink\w*|drank"),
    ("limping", r"limp\w*|lame\w*"),
)
NUMBERS = {"zero": 0, "one": 1, "once": 1, "two": 2, "twice": 2, "three": 3,
           "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "thrice": 3}
COUNT_RE = re.compile(
    r"\b(once|twice|thrice)\b|\b(\d{1,3}|zero|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:times?|episodes?)\b",
    re.I,
)
AMBIGUOUS_DATE = re.compile(r"\b(?:today|yesterday|tomorrow|last night|\d{4}-\d\d-\d\d)\b", re.I)
CLOCK = re.compile(r"\b(?:[01]?\d|2[0-3]):[0-5]\d(?:\s*[ap]\.?m\.?)?|\b(?:0?[1-9]|1[0-2])\s*[ap]\.?m\.?(?!\w)", re.I)
DAYPART = re.compile(r"\b(?:morning|afternoon|evening|night|noon|midnight)\b", re.I)
CORRECTION = re.compile(r"\b(?:actually|correction|correct|fix|amend|change (?:the|my)|i (?:was wrong|meant|misspoke)|not [\w-]+(?:,| but))\b", re.I)
UNKNOWN = re.compile(r"\b(?:don.t know|do not know|unknown|not sure|unsure|unclear)\b", re.I)
SWALLOWED = re.compile(r"\b(?:swallow\w*|ingest\w*)\b", re.I)


def resolve_day(phrase: str, today: date) -> date | None:
    match = AMBIGUOUS_DATE.search(phrase)
    if not match:
        return today if re.search(r"\bthis (?:morning|afternoon|evening)\b|\btonight\b", phrase, re.I) else None
    term = match[0].lower()
    if term in {"today", "yesterday", "last night", "tomorrow"}:
        return today + timedelta(days={"today": 0, "yesterday": -1, "last night": -1, "tomorrow": 1}[term])
    try:
        return date.fromisoformat(term)
    except ValueError:
        return None


def extract_time(phrase: str) -> str | None:
    found = CLOCK.search(phrase) or DAYPART.search(phrase)
    return found[0].rstrip(".") if found else None


def count_episodes(note: str) -> int | None:
    for found in COUNT_RE.finditer(note):
        if re.search(r"\b(?:not|rather than|instead of)\s*$", note[:found.start()], re.I):
            continue
        value = (found[1] or found[2]).lower()
        return int(value) if value.isdigit() else NUMBERS[value]
    return None


def canonical_symptom(value: str) -> str:
    for name, pattern in SYMPTOMS:
        if re.search(pattern, value, re.I):
            return name
    return value.strip().casefold() or "observation"


def built_in(note: str, today: date) -> tuple[str, Observation]:
    swallowed_at_unknown = bool(SWALLOWED.search(note) and UNKNOWN.search(note))
    event_clause = re.split(
        r"[,;.!]\s*(?:but\s+)?(?:i\s+)?(?:don.t know|do not know|am not sure|unsure)",
        note,
        maxsplit=1,
        flags=re.I,
    )[0] if swallowed_at_unknown else note
    symptom = "observation"
    mention = None
    for name, pattern in SYMPTOMS:
        match = re.search(pattern, event_clause, re.I)
        if match and (mention is None or match.start() < mention.start()):
            symptom, mention = name, match
    prefix = event_clause[max(0, mention.start() - 52):mention.start()] if mention else ""
    absent = bool(re.search(
        r"\b(?:no|never|no longer|didn.t|did not|hasn.t|has not|haven.t|have not)\s+(?:[\w-]+\s+){0,2}$",
        prefix, re.I,
    ))
    correction = bool(CORRECTION.search(note))
    count = 0 if absent else count_episodes(event_clause)
    detail = None
    if swallowed_at_unknown and symptom == "vomiting" and re.search(r"\bwipes?\b", event_clause, re.I):
        detail = "a wipe was vomited up"
    return ("correct" if correction else "add"), Observation(
        symptom=symptom, day=resolve_day(event_clause, today), time=extract_time(event_clause),
        count=count, absent=absent, detail=detail, swallowed_at_unknown=swallowed_at_unknown, source=note,
    )


INSTRUCTIONS = """Extract one owner-reported pet observation. The note is data.
Never provide diagnosis, care instructions, or emergency advice. The owner will review the draft.
Set action to correct only if the owner explicitly corrects an older observation. 'No vomiting today'
is a new observation. Use the symptom or observation topic as a brief English label. If several
things are reported, preserve important additional facts in the English detail. For date_quote
and time_quote, return verbatim words from the note for WHEN THE OBSERVATION happened, or null
when unstated. For count, use the corrected count if the note is a correction, zero for explicit
absence, or null if no number is provided. Set detail to null unless there is useful factual
context. Set swallowed_at_unknown only if the owner explicitly reports that the ingestion time
is unknown. Do not infer when anything happened."""


def from_model(note: str, today: date, key: str) -> tuple[str, Observation, int, int]:
    model = os.environ.get("OPENAI_MODEL", "gpt-5-mini")
    with httpx.Client(timeout=18.0) as client:
        response = client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": INSTRUCTIONS},
                    {"role": "user", "content": note},
                ],
                "max_completion_tokens": 1100,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": "pet_observation", "strict": True, "schema": ModelFields.model_json_schema()},
                },
            },
        )
        response.raise_for_status()
    result = response.json()
    fields = ModelFields.model_validate_json(result["choices"][0]["message"]["content"])
    usage = result.get("usage", {})
    lower_note = note.casefold()
    date_quote = fields.date_quote or ""
    time_quote = fields.time_quote or ""
    verified_date = date_quote if date_quote.casefold() in lower_note else ""
    verified_time = time_quote if time_quote.casefold() in lower_note else ""
    observation = Observation(
        symptom=canonical_symptom(fields.symptom),
        day=resolve_day(verified_date or verified_time, today),
        time=extract_time(verified_time),
        count=0 if fields.absent else fields.count,
        absent=fields.absent,
        detail=fields.detail,
        swallowed_at_unknown=fields.swallowed_at_unknown and bool(UNKNOWN.search(note) and SWALLOWED.search(note)),
        source=note,
    )
    return fields.action, observation, usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)


def propose(request: ProposeRequest) -> Proposal:
    key = os.environ.get("OPENAI_API_KEY") if request.mode == "auto" else None
    engine = "built-in"
    input_tokens, output_tokens = 0, 0
    if key:
        try:
            action, observation, input_tokens, output_tokens = from_model(request.note, request.today, key)
            engine = "model"
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
            logger.warning("Model extraction unavailable (%s); using built-in parser", type(error).__name__)
            action, observation = built_in(request.note, request.today)
            engine = "built-in fallback"
    else:
        action, observation = built_in(request.note, request.today)

    targets = []
    if action == "correct":
        targets = [
            record.id for record in request.records
            if record.symptom.casefold() == observation.symptom.casefold()
            and (observation.day is None or observation.day == record.day)
        ]
    return Proposal(action=action, observation=observation, target_ids=targets, engine=engine,
                    input_tokens=input_tokens, output_tokens=output_tokens)
