import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
MAX_CLIP_SECONDS = float(os.getenv("MAX_CLIP_SECONDS", "20"))
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(80 * 1024 * 1024)))
SESSION_TTL_SECONDS = int(os.getenv("SESSION_TTL_SECONDS", "1800"))
LOCAL_RTSP = _flag("LOCAL_RTSP", True)
RATE_LIMIT_PER_HOUR = int(os.getenv("RATE_LIMIT_PER_HOUR", "60"))
VIDEO_RESOLUTION = os.getenv("GEMINI_VIDEO_RESOLUTION", "medium").strip() or "medium"

SAMPLES_DIR = ROOT / "samples"
CLIPS_DIR = ROOT / "backend" / "tmp" / "clips"
CLIPS_DIR.mkdir(parents=True, exist_ok=True)
