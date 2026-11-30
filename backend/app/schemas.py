from pydantic import BaseModel, Field


class Entity(BaseModel):
    name: str
    kind: str
    detail: str


class Event(BaseModel):
    start: str
    end: str
    label: str
    detail: str


class Flag(BaseModel):
    severity: str
    label: str
    detail: str


class SceneReport(BaseModel):
    headline: str
    narrative: str
    setting: str = ""
    entities: list[Entity] = Field(default_factory=list)
    events: list[Event] = Field(default_factory=list)
    flags: list[Flag] = Field(default_factory=list)


class Moment(BaseModel):
    time: str
    note: str


class FollowUp(BaseModel):
    answer: str
    moments: list[Moment] = Field(default_factory=list)


class UsageStats(BaseModel):
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class AnalysisResponse(BaseModel):
    analysis_id: str
    clip_url: str
    model: str
    preset: str
    preset_label: str
    latency_ms: int
    trimmed: bool
    duration_sec: float
    usage: UsageStats
    report: SceneReport


class FollowUpRequest(BaseModel):
    analysis_id: str = Field(min_length=8, max_length=64)
    question: str = Field(min_length=1, max_length=500)


class FollowUpResponse(BaseModel):
    answer: str
    moments: list[Moment]
    latency_ms: int
    usage: UsageStats


class RtspRequest(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    preset: str = "general"
    seconds: int = Field(default=10, ge=4, le=15)


class SampleOut(BaseModel):
    id: str
    title: str
    blurb: str
    credit: str
    media_url: str
