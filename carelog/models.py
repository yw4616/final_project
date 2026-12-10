from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Action = Literal["add", "correct"]


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    symptom: str = Field(min_length=1, max_length=80)
    day: date | None
    time: str | None = Field(max_length=40)
    count: int | None = Field(ge=0, le=999)
    absent: bool | None
    detail: str | None = Field(max_length=250)
    swallowed_at_unknown: bool
    source: str = Field(min_length=1, max_length=1600)


class Record(Observation):
    absent: bool
    id: str = Field(min_length=1, max_length=64)
    revision: int = Field(ge=1)
    saved_at: str = Field(min_length=1, max_length=32)


class ModelFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Action
    symptom: str = Field(min_length=1, max_length=80)
    target_date_quote: str | None
    date_quote: str | None
    time_quote: str | None
    count: int | None = Field(ge=0, le=999)
    absent: bool | None
    detail: str | None = Field(max_length=250)
    swallowed_at_unknown: bool


class ProposeRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    note: str = Field(min_length=1, max_length=1600)
    today: date
    records: list[Record] = Field(default_factory=list, max_length=200)
    mode: Literal["auto", "demo"] = "auto"


class Proposal(BaseModel):
    action: Action
    observation: Observation
    target_ids: list[str]
    engine: Literal["model", "built-in", "built-in fallback"]
    input_tokens: int = 0
    output_tokens: int = 0
    can_add_separately: bool = False


class SummaryRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    pet: str = Field(min_length=1, max_length=60)
    records: list[Record] = Field(min_length=1, max_length=200)
