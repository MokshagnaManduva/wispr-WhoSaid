"""Audio helpers: normalise any upload to 16 kHz mono WAV, and cut clips."""
from __future__ import annotations

import io
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 16000


def to_wav16k(src: Path, dst: Path, max_seconds: float | None = None) -> None:
    """Browsers upload webm/opus or mp4/aac; ffmpeg turns them into 16 kHz mono WAV.

    Uploads are untrusted: ffmpeg may only open plain audio/video containers from this one local
    file (no playlists, concat lists or network), and decoding stops just past the length limit."""
    from .guard import FFMPEG_FORMATS
    if shutil.which("ffmpeg"):
        cmd = ["ffmpeg", "-nostdin", "-loglevel", "error", "-y",
               "-format_whitelist", FFMPEG_FORMATS, "-protocol_whitelist", "file",
               "-i", str(src), "-map", "0:a:0", "-vn", "-sn", "-dn"]
        if max_seconds:
            cmd += ["-t", str(int(max_seconds) + 5)]
        cmd += ["-ac", "1", "-ar", str(SR), "-sample_fmt", "s16", str(dst)]
        res = subprocess.run(cmd, capture_output=True, timeout=300)
        if res.returncode == 0:
            return
        err = res.stderr.decode(errors="ignore")[-200:]
    else:
        err = "ffmpeg not installed"
    # Fallback (local dev without a working ffmpeg): formats libsndfile understands.
    try:
        data, sr = sf.read(str(src), dtype="float32", always_2d=True)
    except Exception:
        raise ValueError(f"unsupported audio format ({err})")
    data = data.mean(axis=1)
    if sr != SR:
        idx = np.linspace(0, len(data) - 1, int(len(data) * SR / sr))
        data = np.interp(idx, np.arange(len(data)), data).astype(np.float32)
    sf.write(str(dst), data, SR, subtype="PCM_16")


def load(path: Path) -> np.ndarray:
    data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    assert sr == SR, f"expected {SR} Hz, got {sr}"
    return data.mean(axis=1)


def duration(path: Path) -> float:
    info = sf.info(str(path))
    return info.frames / info.samplerate


def peaks(path: Path, buckets: int = 600) -> list[float]:
    """Loudest sample per slice, square-rooted so quiet speech still shows, scaled to 0..1."""
    x = np.abs(load(path))
    if len(x) == 0:
        return []
    n = min(buckets, len(x))
    edges = np.linspace(0, len(x), n + 1).astype(int)
    p = np.array([x[a:b].max() if b > a else 0.0 for a, b in zip(edges[:-1], edges[1:])])
    p = np.sqrt(p / (p.max() or 1.0))
    return [round(float(v), 3) for v in p]


def clip_wav(path: Path, start: float, end: float, pad: float = 0.1) -> bytes:
    info = sf.info(str(path))
    s = max(0, int((start - pad) * info.samplerate))
    e = min(info.frames, int((end + pad) * info.samplerate))
    data, sr = sf.read(str(path), start=s, stop=max(e, s + 1), dtype="int16")
    return to_bytes(data, sr)


def clip_mp3(path: Path, start: float, end: float, pad: float = 0.25) -> bytes | None:
    """The same cut as an MP3, which WhatsApp and phones play as audio. None when ffmpeg can't make it."""
    if not shutil.which("ffmpeg"):
        return None
    s = max(0.0, start - pad)
    res = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-ss", f"{s:.3f}", "-t", f"{end + pad - s:.3f}",
                          "-i", str(path), "-vn", "-ac", "1", "-codec:a", "libmp3lame", "-b:a", "64k", "-f", "mp3", "pipe:1"],
                         capture_output=True, timeout=60)
    return res.stdout if res.returncode == 0 and res.stdout else None


def to_bytes(samples: np.ndarray, sr: int = SR) -> bytes:
    buf = io.BytesIO()
    sf.write(buf, samples, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()
