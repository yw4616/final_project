import re

from .models import SummaryRequest


WELLNESS_TOPICS = {"observation", "appetite", "energy", "drinking"}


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
        source = re.sub(r"\s+", " ", record.source).strip().rstrip(".")
        if record.detail:
            content = record.detail.rstrip(".")
        elif record.symptom in WELLNESS_TOPICS or (record.count is None and not record.absent):
            content = f'the owner noted “{source}”'
        else:
            content = f"no {record.symptom} reported" if record.absent else f"{record.symptom} reported"
        if record.count is not None and not record.absent:
            unit = "episode" if record.count == 1 else "episodes"
            content += f" ({record.count} {unit})"
        if record.swallowed_at_unknown:
            content += "; time of swallowing unknown"
        parts.append(f"{when}: {content}.")
    return " ".join(parts)
