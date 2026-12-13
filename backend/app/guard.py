"""Guards for a public deployment: upload checks, rate limits, a processing queue and safe headers.

Keys live only in environment variables. No endpoint returns them, errors never include them, and
uploads are decoded by ffmpeg restricted to plain audio/video containers reading one local file, so a
crafted "playlist" upload can't make it read other files (such as /proc/self/environ).
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from . import config

# Audio formats people actually have: phone voice notes, WhatsApp audio, browser recordings, video files.
ALLOWED_EXTENSIONS = {
    ".webm", ".ogg", ".oga", ".opus", ".mp3", ".m4a", ".mp4", ".aac", ".wav", ".flac", ".3gp", ".amr",
    ".mov", ".mkv", ".caf",
    ".m4v", ".avi", ".mpg", ".mpeg", ".wmv", ".flv", ".ts", ".3g2",      # more video containers (13 Dec)
}
# Files that are a video (their sound track is taken out; they may be as big as MAX_VIDEO_MB). .webm and .ogg
# are usually sound only (a browser recording, a WhatsApp voice note), so they keep the audio limit.
VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".m4v", ".avi", ".mpg", ".mpeg", ".wmv", ".flv", ".ts", ".3gp", ".3g2"}
# ffmpeg demuxers allowed to open an upload (no playlists, concat lists, image sequences or network).
FFMPEG_FORMATS = "mov,mp4,m4a,3gp,3g2,matroska,webm,ogg,wav,mp3,flac,aac,amr,caf,avi,mpeg,mpegts,asf,flv"


def client_key(request: Request) -> str:
    if config.TRUST_PROXY_HEADERS:
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class _Limiter:
    def __init__(self):
        self.hits: dict[tuple[str, str], deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def hit(self, name: str, key: str, limit: int, window: float) -> bool:
        now = time.monotonic()
        with self.lock:
            q = self.hits[(name, key)]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True


_limiter = _Limiter()


def rate_limit(name: str, per_ip: int, total: int, window: float = 3600):
    """A FastAPI dependency: at most `per_ip` calls per visitor and `total` calls overall per window.
    Protects the server's CPU and the owner's Sarvam/Claude credits. RATE_LIMIT_SCALE=0 turns it off."""
    def dep(request: Request) -> None:
        scale = config.RATE_LIMIT_SCALE
        if scale <= 0:
            return
        if not _limiter.hit(name, "*", max(1, int(total * scale)), window) or \
                not _limiter.hit(name, client_key(request), max(1, int(per_ip * scale)), window):
            raise HTTPException(429, "Too many requests. Please wait a few minutes and try again.")
    return dep


# ---- processing queue: voice separation is CPU-heavy, so only a few run at once ----

_jobs = threading.BoundedSemaphore(config.MAX_PARALLEL_JOBS)
_waiting = 0
_waiting_lock = threading.Lock()


def queue_full() -> bool:
    return _waiting >= config.MAX_QUEUED_JOBS


def run_queued(on_wait, fn, *args) -> None:
    """Run fn(*args) when a processing slot is free (call from a background thread)."""
    global _waiting
    with _waiting_lock:
        _waiting += 1
    try:
        if not _jobs.acquire(blocking=False):
            on_wait()
            _jobs.acquire()
    finally:
        with _waiting_lock:
            _waiting -= 1
    try:
        fn(*args)
    finally:
        _jobs.release()


# ---- request size + safe headers ----

UPLOAD_PATHS = ("/api/recordings", "/api/people", "/api/stt")


class GuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method == "POST" and request.url.path in UPLOAD_PATHS:
            length = request.headers.get("content-length")
            if length and length.isdigit() and int(length) > max(config.MAX_UPLOAD_BYTES, config.MAX_VIDEO_BYTES) + 1_000_000:
                return JSONResponse(status_code=413, content={
                    "detail": f"That file is too big. The limit is {config.MAX_UPLOAD_MB} MB for audio and {config.MAX_VIDEO_MB} MB for video."})
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        # Only this site and the Hugging Face Space page may show the app in a frame.
        response.headers.setdefault("Content-Security-Policy",
                                    "frame-ancestors 'self' https://huggingface.co https://*.hf.space")
        response.headers.setdefault("Permissions-Policy", "microphone=(self), camera=(), geolocation=()")
        return response
