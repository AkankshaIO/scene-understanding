import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .config import CLIPS_DIR, SESSION_TTL_SECONDS


@dataclass
class Session:
    analysis_id: str
    clip_path: Path
    file_name: str
    file_uri: str
    mime_type: str
    preset: str
    model: str
    duration_sec: float
    headline: str
    created_at: float


class SessionStore:
    def __init__(self) -> None:
        self._items: dict[str, Session] = {}
        self._lock = threading.Lock()

    def put(self, session: Session) -> None:
        with self._lock:
            self._items[session.analysis_id] = session

    def get(self, analysis_id: str) -> Session | None:
        with self._lock:
            session = self._items.get(analysis_id)
            if session is None:
                return None
            if time.time() - session.created_at > SESSION_TTL_SECONDS:
                self._items.pop(analysis_id, None)
                return None
            return session

    def expired(self) -> list[Session]:
        cutoff = time.time() - SESSION_TTL_SECONDS
        with self._lock:
            stale = [item for item in self._items.values() if item.created_at <= cutoff]
            for item in stale:
                self._items.pop(item.analysis_id, None)
            return stale


SESSIONS = SessionStore()


def clip_path(analysis_id: str) -> Path:
    return CLIPS_DIR / f"{analysis_id}.mp4"
