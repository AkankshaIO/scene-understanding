import asyncio
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, gemini_client, report
from .catalog import BY_ID, SAMPLES
from .prompts import PRESETS
from .schemas import (
    AnalysisResponse,
    FollowUpRequest,
    FollowUpResponse,
    RtspRequest,
    SampleOut,
    UsageStats,
)
from .sessions import SESSIONS, Session, clip_path
from .video import VideoError, capture_rtsp, normalize

_hits: dict[str, deque[float]] = defaultdict(deque)
_hits_lock = asyncio.Lock()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    task = asyncio.create_task(_sweep())
    yield
    task.cancel()


app = FastAPI(title="Scene", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(gemini_client.GeminiError)
async def gemini_error(_request: Request, exc: gemini_client.GeminiError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(VideoError)
async def video_error(_request: Request, exc: VideoError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


async def _sweep() -> None:
    while True:
        await asyncio.sleep(60)
        for session in SESSIONS.expired():
            session.clip_path.unlink(missing_ok=True)
            key = config.GEMINI_API_KEY
            if key:
                await asyncio.to_thread(gemini_client.delete_remote, key, session.file_name)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "local"


async def _limit(request: Request) -> None:
    if config.RATE_LIMIT_PER_HOUR <= 0:
        return
    now = time.time()
    ip = _client_ip(request)
    async with _hits_lock:
        bucket = _hits[ip]
        while bucket and now - bucket[0] > 3600:
            bucket.popleft()
        if len(bucket) >= config.RATE_LIMIT_PER_HOUR:
            raise HTTPException(
                status_code=429,
                detail="This demo has hit its hourly limit on this machine. Paste another key using “Using a key from this tab”, or try again in a little while.",
            )
        bucket.append(now)


def _key(header: str | None) -> str:
    pasted = (header or "").strip()
    if pasted:
        return pasted
    if config.GEMINI_API_KEY:
        return config.GEMINI_API_KEY
    raise HTTPException(
        status_code=503,
        detail="Add GEMINI_API_KEY to the .env file, or paste a key in the page.",
    )


def _preset(name: str) -> str:
    if name not in PRESETS:
        raise HTTPException(status_code=400, detail="Choose a general, safety, or retail lens.")
    return name


async def _save_upload(upload: UploadFile, dest) -> None:
    size = 0
    try:
        with dest.open("wb") as handle:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > config.MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="That clip is larger than 80 MB.")
                handle.write(chunk)
    except Exception:
        dest.unlink(missing_ok=True)
        raise
    if size == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="That clip was empty.")


async def _analyze_path(request: Request, source, preset: str, api_key: str, cleanup_source: bool) -> AnalysisResponse:
    preset = _preset(preset)
    await _limit(request)
    analysis_id = uuid.uuid4().hex
    destination = clip_path(analysis_id)
    started = time.perf_counter()
    try:
        prepared = await asyncio.to_thread(normalize, source, destination, config.MAX_CLIP_SECONDS)
        name, uri, mime_type, scene, usage = await asyncio.to_thread(
            gemini_client.analyze_file,
            api_key,
            config.GEMINI_MODEL,
            str(destination),
            preset,
            config.VIDEO_RESOLUTION,
        )
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        if cleanup_source:
            source.unlink(missing_ok=True)

    scene = report.tidy_report(scene, prepared.duration_sec)
    SESSIONS.put(
        Session(
            analysis_id=analysis_id,
            clip_path=destination,
            file_name=name,
            file_uri=uri,
            mime_type=mime_type,
            preset=preset,
            model=config.GEMINI_MODEL,
            duration_sec=prepared.duration_sec,
            headline=scene.headline,
            created_at=time.time(),
        )
    )
    return AnalysisResponse(
        analysis_id=analysis_id,
        clip_url=f"/api/clips/{analysis_id}",
        model=config.GEMINI_MODEL,
        preset=preset,
        preset_label=PRESETS[preset]["label"],
        latency_ms=int((time.perf_counter() - started) * 1000),
        trimmed=prepared.trimmed,
        duration_sec=round(prepared.duration_sec, 2),
        usage=usage,
        report=scene,
    )


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "model": config.GEMINI_MODEL,
        "gemini_configured": bool(config.GEMINI_API_KEY),
        "rtsp_enabled": config.LOCAL_RTSP,
        "max_clip_seconds": config.MAX_CLIP_SECONDS,
        "session_ttl_seconds": config.SESSION_TTL_SECONDS,
    }


@app.get("/api/samples", response_model=list[SampleOut])
def samples() -> list[SampleOut]:
    available = []
    for sample in SAMPLES:
        if (config.SAMPLES_DIR / sample.filename).exists():
            available.append(
                SampleOut(
                    id=sample.id,
                    title=sample.title,
                    blurb=sample.blurb,
                    credit=sample.credit,
                    media_url=f"/api/samples/{sample.id}/media",
                )
            )
    return available


@app.get("/api/samples/{sample_id}/media")
def sample_media(sample_id: str) -> FileResponse:
    sample = BY_ID.get(sample_id)
    if sample is None:
        raise HTTPException(status_code=404, detail="Unknown sample.")
    path = config.SAMPLES_DIR / sample.filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="That sample is not on this machine.")
    return FileResponse(path, media_type="video/mp4", filename=sample.filename)


@app.get("/api/clips/{analysis_id}")
def clip_media(analysis_id: str) -> FileResponse:
    session = SESSIONS.get(analysis_id)
    if session is None or not session.clip_path.exists():
        raise HTTPException(status_code=404, detail="That clip has expired.")
    return FileResponse(session.clip_path, media_type="video/mp4")


@app.post("/api/analyze", response_model=AnalysisResponse)
async def analyze(
    request: Request,
    preset: str = Form("general"),
    sample_id: str = Form(""),
    video: UploadFile | None = File(None),
    x_gemini_key: str | None = Header(default=None),
) -> AnalysisResponse:
    api_key = _key(x_gemini_key)
    chosen = sample_id.strip()
    if chosen:
        sample = BY_ID.get(chosen)
        if sample is None:
            raise HTTPException(status_code=404, detail="Unknown sample.")
        source = config.SAMPLES_DIR / sample.filename
        if not source.exists():
            raise HTTPException(status_code=404, detail="That sample is not on this machine.")
        return await _analyze_path(request, source, preset, api_key, cleanup_source=False)
    if video is None:
        raise HTTPException(status_code=400, detail="Choose a sample or upload a short clip.")
    raw = config.CLIPS_DIR / f"upload-{uuid.uuid4().hex}"
    await _save_upload(video, raw)
    return await _analyze_path(request, raw, preset, api_key, cleanup_source=True)


@app.post("/api/rtsp", response_model=AnalysisResponse)
async def analyze_rtsp(
    body: RtspRequest,
    request: Request,
    x_gemini_key: str | None = Header(default=None),
) -> AnalysisResponse:
    if not config.LOCAL_RTSP:
        raise HTTPException(status_code=403, detail="RTSP capture is turned off on this server.")
    api_key = _key(x_gemini_key)
    await _limit(request)
    preset = _preset(body.preset)
    analysis_id = uuid.uuid4().hex
    destination = clip_path(analysis_id)
    started = time.perf_counter()
    try:
        prepared = await asyncio.to_thread(capture_rtsp, body.url, destination, body.seconds)
        name, uri, mime_type, scene, usage = await asyncio.to_thread(
            gemini_client.analyze_file,
            api_key,
            config.GEMINI_MODEL,
            str(destination),
            preset,
            config.VIDEO_RESOLUTION,
        )
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    scene = report.tidy_report(scene, prepared.duration_sec)
    SESSIONS.put(
        Session(
            analysis_id=analysis_id,
            clip_path=destination,
            file_name=name,
            file_uri=uri,
            mime_type=mime_type,
            preset=preset,
            model=config.GEMINI_MODEL,
            duration_sec=prepared.duration_sec,
            headline=scene.headline,
            created_at=time.time(),
        )
    )
    return AnalysisResponse(
        analysis_id=analysis_id,
        clip_url=f"/api/clips/{analysis_id}",
        model=config.GEMINI_MODEL,
        preset=preset,
        preset_label=PRESETS[preset]["label"],
        latency_ms=int((time.perf_counter() - started) * 1000),
        trimmed=False,
        duration_sec=round(prepared.duration_sec, 2),
        usage=usage,
        report=scene,
    )


@app.post("/api/followup", response_model=FollowUpResponse)
async def followup(
    body: FollowUpRequest,
    request: Request,
    x_gemini_key: str | None = Header(default=None),
) -> FollowUpResponse:
    question = body.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Ask a question about the current clip.")
    session = SESSIONS.get(body.analysis_id.strip())
    if session is None:
        raise HTTPException(status_code=404, detail="That clip has expired. Read it again, then ask.")
    api_key = _key(x_gemini_key)
    await _limit(request)
    started = time.perf_counter()
    follow, usage = await asyncio.to_thread(
        gemini_client.ask_followup,
        api_key,
        session.model,
        session.file_uri,
        session.mime_type,
        session.preset,
        session.headline,
        question,
        config.VIDEO_RESOLUTION,
    )
    follow = report.tidy_followup(follow, session.duration_sec)
    return FollowUpResponse(
        answer=follow.answer,
        moments=follow.moments,
        latency_ms=int((time.perf_counter() - started) * 1000),
        usage=usage or UsageStats(),
    )


_dist = config.ROOT / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
else:

    @app.get("/")
    def root() -> dict:
        return {"service": "scene", "ui": "http://127.0.0.1:5173", "health": "/api/health"}
