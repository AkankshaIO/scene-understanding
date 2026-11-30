PRESETS: dict[str, dict[str, str]] = {
    "general": {
        "label": "General",
        "lens": (
            "Describe the place, who is in it, and what they do. "
            "Flags are only for something unusual or unsafe."
        ),
    },
    "safety": {
        "label": "Workplace safety",
        "lens": (
            "Read the clip as a workplace. Note protective equipment, machinery, "
            "vehicles, walking paths, and anything a safety lead would mark. "
            "Flags carry the findings: missing protection, a person near moving "
            "equipment, a blocked path, or a slip or fall risk."
        ),
    },
    "retail": {
        "label": "Retail floor",
        "lens": (
            "Read the clip as a shop or cafe floor. Note staff, customers, "
            "merchandise, counters, and handoffs. Flags cover unattended goods, "
            "a crowded queue, or a handoff that looks incomplete."
        ),
    },
}

SYSTEM_INSTRUCTION = """You watch a short video and write a scene report for a client.
Report only what the picture or soundtrack supports. When something is ambiguous, say so in that field instead of guessing.
Do not invent names, brands, or spoken words.
Timestamps are MM:SS measured from the first frame. Order events from earliest to latest.
Prefer four to seven events when the clip has action, and fewer when the scene barely changes. Each event is something a viewer could point at.
The flags list stays empty when nothing in the lens applies. Use alert only when a person on site would want to look up now."""

SCENE_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "headline": {
            "type": "string",
            "description": "One sentence a client could repeat. Eighteen words or fewer.",
        },
        "narrative": {
            "type": "string",
            "description": "Three to five sentences of what happens, in order.",
        },
        "setting": {
            "type": "string",
            "description": "Where this is, in a short phrase.",
        },
        "entities": {
            "type": "array",
            "maxItems": 8,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {"type": "string"},
                    "kind": {
                        "type": "string",
                        "enum": ["person", "object", "vehicle", "animal", "place"],
                    },
                    "detail": {"type": "string"},
                },
                "required": ["name", "kind", "detail"],
            },
        },
        "events": {
            "type": "array",
            "maxItems": 8,
            "description": "Moments in order. Times are MM:SS from the start of the clip.",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "start": {"type": "string", "description": "MM:SS"},
                    "end": {"type": "string", "description": "MM:SS"},
                    "label": {"type": "string"},
                    "detail": {"type": "string"},
                },
                "required": ["start", "end", "label", "detail"],
            },
        },
        "flags": {
            "type": "array",
            "maxItems": 6,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "severity": {"type": "string", "enum": ["info", "watch", "alert"]},
                    "label": {"type": "string"},
                    "detail": {"type": "string"},
                },
                "required": ["severity", "label", "detail"],
            },
        },
    },
    "required": ["headline", "narrative", "setting", "entities", "events", "flags"],
}

FOLLOWUP_SCHEMA: dict = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "answer": {
            "type": "string",
            "description": "A direct answer in a few sentences, grounded in the clip.",
        },
        "moments": {
            "type": "array",
            "maxItems": 4,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "time": {"type": "string", "description": "MM:SS"},
                    "note": {"type": "string"},
                },
                "required": ["time", "note"],
            },
        },
    },
    "required": ["answer", "moments"],
}


def scene_prompt(preset: str) -> str:
    lens = PRESETS[preset]["lens"]
    return (
        f"Lens: {lens}\n\n"
        "Write the scene report for this clip. "
        "The text prompt comes after the video, so base every field on the video."
    )


def followup_prompt(preset: str, headline: str, question: str) -> str:
    lens = PRESETS[preset]["lens"]
    return (
        f"Lens: {lens}\n"
        f"A first pass summarized the clip as: {headline}\n\n"
        "Answer the question from the clip itself. "
        "Cite one to three timestamps as MM:SS when the answer depends on a moment. "
        "If the clip does not show the answer, say that.\n\n"
        f"Question: {question}"
    )
