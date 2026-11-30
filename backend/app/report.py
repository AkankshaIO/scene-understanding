import re

from .schemas import Event, Flag, FollowUp, Moment, SceneReport

_KINDS = {"person", "object", "vehicle", "animal", "place"}
_SEVERITY = {"info", "watch", "alert"}


def _seconds(value: str) -> float | None:
    text = value.strip()
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        return float(text)
    parts = text.split(":")
    try:
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    except ValueError:
        return None
    return None


def _stamp(seconds: float, duration: float) -> str:
    bounded = min(max(seconds, 0.0), max(duration, 0.0))
    whole = int(bounded)
    return f"{whole // 60:02d}:{whole % 60:02d}"


def tidy_report(report: SceneReport, duration: float) -> SceneReport:
    events: list[Event] = []
    for event in report.events:
        start = _seconds(event.start)
        end = _seconds(event.end)
        if start is None:
            continue
        if end is None or end < start:
            end = start
        events.append(
            event.model_copy(
                update={
                    "start": _stamp(start, duration),
                    "end": _stamp(end, duration),
                    "label": event.label.strip() or "Moment",
                    "detail": event.detail.strip(),
                }
            )
        )
    events.sort(key=lambda item: item.start)
    entities = []
    for entity in report.entities:
        kind = entity.kind.strip().lower()
        entities.append(
            entity.model_copy(
                update={
                    "name": entity.name.strip(),
                    "kind": kind if kind in _KINDS else "object",
                    "detail": entity.detail.strip(),
                }
            )
        )
    flags: list[Flag] = []
    for flag in report.flags:
        severity = flag.severity.strip().lower()
        flags.append(
            flag.model_copy(
                update={
                    "severity": severity if severity in _SEVERITY else "info",
                    "label": flag.label.strip(),
                    "detail": flag.detail.strip(),
                }
            )
        )
    return report.model_copy(
        update={
            "headline": report.headline.strip(),
            "narrative": report.narrative.strip(),
            "setting": report.setting.strip(),
            "entities": [item for item in entities if item.name],
            "events": events,
            "flags": [item for item in flags if item.label],
        }
    )


def tidy_followup(follow: FollowUp, duration: float) -> FollowUp:
    moments: list[Moment] = []
    for moment in follow.moments:
        seconds = _seconds(moment.time)
        if seconds is None:
            continue
        moments.append(
            Moment(time=_stamp(seconds, duration), note=moment.note.strip())
        )
    return FollowUp(answer=follow.answer.strip(), moments=moments)
