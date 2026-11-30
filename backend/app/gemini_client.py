import json
import re
import time

from google import genai
from google.genai.errors import APIError

from . import prompts
from .schemas import FollowUp, SceneReport, UsageStats


class GeminiError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def _state_name(uploaded: object) -> str:
    state = getattr(uploaded, "state", None)
    if state is None:
        return ""
    value = getattr(state, "value", state)
    return str(value).upper()


def _usage(interaction: object) -> UsageStats:
    usage = getattr(interaction, "usage", None)
    if usage is None:
        return UsageStats()
    return UsageStats(
        input_tokens=getattr(usage, "total_input_tokens", None),
        output_tokens=getattr(usage, "total_output_tokens", None),
        total_tokens=getattr(usage, "total_tokens", None),
    )


def _public_error(exc: APIError) -> GeminiError:
    code = exc.code or 502
    text = str(exc)
    if code in {401, 403} or "API_KEY_INVALID" in text or "API key" in text:
        return GeminiError(401, "That Gemini key was rejected. Check it in AI Studio and try again.")
    if code == 429 or "RESOURCE_EXHAUSTED" in text:
        return GeminiError(
            429,
            "This Gemini key is out of quota for now. It resets at midnight Pacific. Paste another key using “Using a key from this tab”.",
        )
    if code == 400:
        return GeminiError(400, "Gemini could not read that request. Try a shorter MP4.")
    return GeminiError(502, "Gemini did not return a scene report. Try the clip again.")


def _parse_json(text: str) -> dict:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GeminiError(502, "Gemini returned a report that was not valid JSON.") from exc
    if not isinstance(payload, dict):
        raise GeminiError(502, "Gemini returned a report in an unexpected shape.")
    for key in ("entities", "events", "flags", "moments"):
        if payload.get(key) is None:
            payload[key] = []
    return payload


def _client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


def upload_video(api_key: str, path: str, mime_type: str = "video/mp4") -> tuple[str, str, str]:
    client = _client(api_key)
    try:
        uploaded = client.files.upload(file=path, config={"mime_type": mime_type})
    except APIError as exc:
        raise _public_error(exc) from exc

    deadline = time.time() + 90
    name = uploaded.name or ""
    while True:
        state = _state_name(uploaded)
        if state == "ACTIVE":
            break
        if state == "FAILED":
            _delete(client, name)
            raise GeminiError(400, "Gemini could not process that clip.")
        if time.time() > deadline:
            _delete(client, name)
            raise GeminiError(504, "Gemini took too long to accept the clip.")
        time.sleep(1)
        try:
            uploaded = client.files.get(name=name)
        except APIError as exc:
            raise _public_error(exc) from exc

    uri = uploaded.uri or ""
    if not name or not uri:
        raise GeminiError(502, "Gemini accepted the clip without a file reference.")
    return name, uri, uploaded.mime_type or mime_type


def delete_remote(api_key: str, file_name: str) -> None:
    if not file_name:
        return
    try:
        _delete(_client(api_key), file_name)
    except APIError:
        return


def _delete(client: genai.Client, file_name: str) -> None:
    if file_name:
        client.files.delete(name=file_name)


def _video_part(uri: str, mime_type: str, resolution: str) -> dict:
    return {
        "type": "video",
        "uri": uri,
        "mime_type": mime_type,
        "processing": {"type": "static"},
        "resolution": resolution,
    }


def _complete(api_key: str, model: str, system: str, parts: list, schema: dict) -> object:
    # Keep this client alive for the whole call. Dropping it closes the HTTP
    # connection that the interactions request is still using.
    client = _client(api_key)
    try:
        interaction = client.interactions.create(
            model=model,
            system_instruction=system,
            input=parts,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": schema,
            },
            generation_config={"temperature": 0.4, "max_output_tokens": 2048},
            timeout=180,
        )
    except APIError as exc:
        raise _public_error(exc) from exc
    status = str(getattr(interaction, "status", "")).lower()
    if "fail" in status or not (getattr(interaction, "output_text", "") or "").strip():
        raise GeminiError(502, "Gemini did not return a scene report. Try the clip again.")
    return interaction


def analyze_file(
    api_key: str,
    model: str,
    path: str,
    preset: str,
    resolution: str,
) -> tuple[str, str, str, SceneReport, UsageStats]:
    name, uri, mime_type = upload_video(api_key, path)
    try:
        interaction = _complete(
            api_key,
            model,
            prompts.SYSTEM_INSTRUCTION,
            [_video_part(uri, mime_type, resolution), {"type": "text", "text": prompts.scene_prompt(preset)}],
            prompts.SCENE_SCHEMA,
        )
        report = SceneReport.model_validate(_parse_json(interaction.output_text or ""))
    except GeminiError:
        delete_remote(api_key, name)
        raise
    except Exception as exc:
        delete_remote(api_key, name)
        raise GeminiError(502, "Gemini returned a report that did not match the expected fields.") from exc
    return name, uri, mime_type, report, _usage(interaction)


def ask_followup(
    api_key: str,
    model: str,
    uri: str,
    mime_type: str,
    preset: str,
    headline: str,
    question: str,
    resolution: str,
) -> tuple[FollowUp, UsageStats]:
    interaction = _complete(
        api_key,
        model,
        prompts.SYSTEM_INSTRUCTION,
        [
            _video_part(uri, mime_type, resolution),
            {"type": "text", "text": prompts.followup_prompt(preset, headline, question)},
        ],
        prompts.FOLLOWUP_SCHEMA,
    )
    try:
        follow = FollowUp.model_validate(_parse_json(interaction.output_text or ""))
    except GeminiError:
        raise
    except Exception as exc:
        raise GeminiError(502, "Gemini returned an answer that did not match the expected fields.") from exc
    return follow, _usage(interaction)
