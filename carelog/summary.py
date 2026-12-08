import re

from .agent import CORRECTION, DATE_CONTRAST, DATE_TERM
from .models import Record, SummaryRequest


WELLNESS_TOPICS = {"observation", "appetite", "energy", "drinking"}
TRAILING_DAY = re.compile(rf"\s+{DATE_TERM}$", re.I)


def clean_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", value or "").strip().rstrip(".")


def supporting_detail(record: Record) -> str:
    detail = clean_text(record.detail)
    source = clean_text(record.source)
    wellness = record.symptom in WELLNESS_TOPICS

    # A copied note can repeat its old relative date or its old episode count.
    # The structured record always supplies those fields to the handoff.
    source_can_fill_gaps = record.revision == 1 and (
        wellness or (record.count is None and not record.absent)
    )
    if detail and detail.casefold() == source.casefold():
        detail = clean_text(TRAILING_DAY.sub("", source)) if source_can_fill_gaps else ""
    elif not detail and source_can_fill_gaps:
        detail = clean_text(TRAILING_DAY.sub("", source))
    if CORRECTION.search(detail) or DATE_CONTRAST.search(detail):
        return ""
    return detail


def make_summary(request: SummaryRequest) -> str:
    ordered = sorted(request.records, key=lambda record: (record.day is None, record.day, record.saved_at))
    parts = [f"Owner-reported observations for {request.pet}:"]
    for record in ordered:
        date = record.day
        when = f"{date:%b} {date.day}, {date.year}" if date else "date unknown"
        if record.time:
            when += f" ({record.time})"
        elif not date:
            when += ", time unknown"

        detail = supporting_detail(record)
        if record.absent:
            content = f"no {record.symptom} reported"
        elif record.symptom in WELLNESS_TOPICS and detail:
            content, detail = detail, ""
        else:
            content = f"{record.symptom} reported"
        if record.count is not None and not record.absent:
            unit = "episode" if record.count == 1 else "episodes"
            content += f" ({record.count} {unit})"
        if detail:
            content += f". {detail[0].upper()}{detail[1:]}"
        if record.swallowed_at_unknown:
            content += "; time of swallowing unknown"
        parts.append(f"{when}: {content}.")
    return " ".join(parts)
