import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse


class VideoError(Exception):
    pass


@dataclass
class PreparedClip:
    duration_sec: float
    trimmed: bool


def _run(args: list[str], timeout: float) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            args,
            check=False,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise VideoError("That took too long to read.") from exc
    except FileNotFoundError as exc:
        raise VideoError("ffmpeg is not installed on this machine.") from exc


def probe_duration(path: Path) -> float:
    if shutil.which("ffprobe") is None:
        raise VideoError("ffprobe is not installed on this machine.")
    result = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(path),
        ],
        timeout=20,
    )
    if result.returncode != 0:
        raise VideoError("Could not read that clip.")
    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise VideoError("Could not read that clip.") from exc
    streams = payload.get("streams") or []
    if not any(stream.get("codec_type") == "video" for stream in streams):
        raise VideoError("That file has no video track.")
    raw = (payload.get("format") or {}).get("duration")
    try:
        duration = float(raw)
    except (TypeError, ValueError) as exc:
        raise VideoError("Could not tell how long that clip is.") from exc
    if duration <= 0.4:
        raise VideoError("That clip is too short to analyze.")
    return duration


def normalize(src: Path, dest: Path, max_seconds: float) -> PreparedClip:
    if shutil.which("ffmpeg") is None:
        raise VideoError("ffmpeg is not installed on this machine.")
    original = probe_duration(src)
    dest.parent.mkdir(parents=True, exist_ok=True)
    result = _run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src),
            "-t",
            f"{max_seconds:.2f}",
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-vf",
            "scale='min(960,iw)':-2",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "64k",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        timeout=90,
    )
    if result.returncode != 0 or not dest.exists():
        dest.unlink(missing_ok=True)
        raise VideoError("Could not prepare that clip for analysis.")
    duration = probe_duration(dest)
    return PreparedClip(duration_sec=duration, trimmed=original > max_seconds + 0.25)


def capture_rtsp(url: str, dest: Path, seconds: int) -> PreparedClip:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"rtsp", "rtsps"} or not parsed.hostname:
        raise VideoError("Use an rtsp:// or rtsps:// address.")
    if shutil.which("ffmpeg") is None:
        raise VideoError("ffmpeg is not installed on this machine.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    result = _run(
        [
            "ffmpeg",
            "-y",
            "-rtsp_transport",
            "tcp",
            "-i",
            url.strip(),
            "-t",
            str(seconds),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0?",
            "-vf",
            "scale='min(960,iw)':-2",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-b:a",
            "64k",
            "-movflags",
            "+faststart",
            str(dest),
        ],
        timeout=seconds + 25,
    )
    if result.returncode != 0 or not dest.exists() or dest.stat().st_size < 1000:
        dest.unlink(missing_ok=True)
        raise VideoError("Could not record that stream. Check the address and that the camera is reachable from this machine.")
    duration = probe_duration(dest)
    return PreparedClip(duration_sec=duration, trimmed=False)
