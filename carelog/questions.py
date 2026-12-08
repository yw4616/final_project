import logging
import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .agent import SYMPTOMS, canonical_symptom, resolve_day
from .models import Record
from .vertex import VertexError, VertexSettings, generate_json

logger = logging.getLogger(__name__)
OPERATIONS = ("latest", "count", "list", "unsupported")
QUESTION_FIELDS = {
    "operation": {"type": "STRING", "enum": list(OPERATIONS)},
    "symptom": {"type": "STRING", "nullable": True},
    "start_day": {"type": "STRING", "nullable": True},
    "end_day": {"type": "STRING", "nullable": True},
}
QUESTION_SCHEMA = {"type": "OBJECT", "properties": QUESTION_FIELDS, "required": list(QUESTION_FIELDS)}

INSTRUCTIONS = """Interpret a question about saved pet observations. Return a query plan only.
Never answer with a diagnosis, risk assessment, recommendation, or treatment. For
these and any question outside the confirmed records, use unsupported. Use latest
for a most recent event, count for a requested total, and list for what was recorded
or whether a symptom was recorded. Return a brief English symptom label, or null for
questions about the entire timeline. If a date is requested, resolve it relative to
the supplied local date. start_day and end_day are inclusive ISO dates, both null
when the user did not restrict the dates. 'Today' means both bounds equal today.
For requests to add, delete or correct a record, use unsupported."""


class TimelineQuestion(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1600)
    today: date
    records: list[Record] = Field(default_factory=list, max_length=200)


class QueryPlan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    operation: Literal["latest", "count", "list", "unsupported"]
    symptom: str | None = Field(max_length=80)
    start_day: date | None
    end_day: date | None


class TimelineAnswer(BaseModel):
    text: str
    record_ids: list[str] = Field(default_factory=list)
    engine: Literal["model", "built-in", "built-in fallback"] = "built-in"


def parse_basic(question: str, today: date) -> QueryPlan:
    symptom = next((label for label, pattern in SYMPTOMS if re.search(pattern, question, re.I)), None)
    if symptom is None:
        symptom = next((label for label, pattern in (
            ("dry heaving", r"干呕"), ("vomiting", r"呕吐|吐"), ("diarrhea", r"腹泻|拉稀"),
            ("appetite", r"胃口|食欲"), ("coughing", r"咳嗽"),
        ) if re.search(pattern, question)), None)

    week = bool(re.search(r"\b(?:past|last) (?:7|seven) days\b|过去[七7]天", question, re.I))
    if re.search(r"\b(?:diagnos\w*|medicine|medical advice|emergency|treat\w*|dosage|danger\w*|why|should I)\b|就医|用药|严重吗|为什么", question, re.I):
        operation = "unsupported"
    elif re.search(r"\b(?:how many|count|number of)\b|几次|多少", question, re.I):
        operation = "count"
    elif not week and re.search(r"\b(?:latest|last|most recent|when did)\b|上次|最近一次|什么时候", question, re.I):
        operation = "latest"
    elif re.search(r"\b(?:what|show|list|did|log|records?|observations?)\b|记录|有没有", question, re.I):
        operation = "list"
    else:
        operation = "unsupported"

    day = resolve_day(question, today)
    if "昨天" in question:
        day = today - timedelta(days=1)
    elif "今天" in question:
        day = today
    if week:
        return QueryPlan(operation=operation, symptom=symptom, start_day=today - timedelta(days=6), end_day=today)
    return QueryPlan(operation=operation, symptom=symptom, start_day=day, end_day=day)


def describe(record: Record) -> str:
    when = f"{record.day:%b} {record.day.day}, {record.day.year}" if record.day else "date unknown"
    if record.time:
        when += f" ({record.time})"
    symptom = "no " + record.symptom if record.absent else record.symptom
    episodes = "" if record.absent or record.count is None else f" ({record.count} {'episode' if record.count == 1 else 'episodes'})"
    unknown = ", time of swallowing unknown" if record.swallowed_at_unknown else ""
    return f"{when}: {symptom}{episodes}{unknown}"


def query_timeline(request: TimelineQuestion) -> TimelineAnswer:
    if not request.records:
        return TimelineAnswer(text="There are no confirmed observations in your timeline yet.")
    settings = VertexSettings.configured()
    engine = "built-in"
    if settings:
        try:
            plan, _, _ = generate_json(
                f"Local date: {request.today.isoformat()}\nQuestion: {request.question}",
                INSTRUCTIONS, settings, QUESTION_SCHEMA, QueryPlan,
            )
            if plan.start_day and plan.end_day and plan.start_day > plan.end_day:
                raise ValueError("Reversed date range")
            engine = "model"
        except (VertexError, ValueError, TypeError, KeyError, AttributeError) as error:
            logger.warning("Vertex AI timeline question unavailable (%s)", type(error).__name__)
            plan = parse_basic(request.question, request.today)
            engine = "built-in fallback"
    else:
        plan = parse_basic(request.question, request.today)

    if plan.operation == "unsupported":
        return TimelineAnswer(
            text="I can answer questions about dates, episode counts, and confirmed observations in your timeline.",
            engine=engine,
        )
    symptom = canonical_symptom(plan.symptom) if plan.symptom else None
    matches = [
        record for record in request.records
        if (not symptom or canonical_symptom(record.symptom) == symptom)
        and (plan.start_day is None or (record.day is not None and record.day >= plan.start_day))
        and (plan.end_day is None or (record.day is not None and record.day <= plan.end_day))
    ]
    if plan.operation == "latest" and symptom:
        matches = [record for record in matches if not record.absent]
    matches.sort(key=lambda record: (record.day or date.min, record.saved_at), reverse=True)
    if not matches:
        return TimelineAnswer(text="I found no matching confirmed observations for that question.", engine=engine)

    if plan.operation == "latest":
        latest_day = matches[0].day
        latest = [record for record in matches if record.day == latest_day]
        if latest_day is None:
            text = "The matching observations have no recorded date."
        else:
            text = "Most recent dated " + ("match" if len(latest) == 1 else "matches") + " — "
            text += "; ".join(describe(record) for record in latest[:5]) + "."
            if len(latest) > 5:
                text += f" There are {len(latest) - 5} more matching records on that date."
            if any(record.day is None for record in matches):
                text += " Some matching records have no date."
        return TimelineAnswer(text=text, record_ids=[record.id for record in latest[:5]], engine=engine)

    if plan.operation == "count" and symptom:
        reported = [record for record in matches if not record.absent]
        total = sum(record.count for record in reported if record.count is not None)
        unknown = sum(record.count is None for record in reported)
        if unknown:
            missing = "observation has" if unknown == 1 else "observations have"
            text = f"{symptom.capitalize()}: {total} known episodes; {unknown} confirmed {missing} no episode count."
        else:
            text = f"{symptom.capitalize()}: {total} {'episode' if total == 1 else 'episodes'} in matching confirmed observations."
    elif plan.operation == "count":
        text = f"I found {len(matches)} matching confirmed {'record' if len(matches) == 1 else 'records'}."
    else:
        text = "Matching confirmed observations — " + "; ".join(describe(record) for record in matches[:5]) + "."
        if len(matches) > 5:
            text += f" Showing 5 of {len(matches)} records."
    return TimelineAnswer(text=text, record_ids=[record.id for record in matches[:5]], engine=engine)
