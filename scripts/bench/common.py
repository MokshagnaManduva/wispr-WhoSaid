"""Shared paths and loaders for the WhoSaid diarization benchmark.

Benchmark data lives outside the repo (BENCH_DATA, default ~/projects/wisperflow-bench-data):
  diarbench/<Language>/test.parquet   raw Indic DiarBench files (CC BY 4.0)
  clean/<sample_id>.wav               16 kHz mono audio of each selected sample
  clean/<sample_id>.json              reference speaker turns
  noisy/<condition>/<sample_id>.wav   the same audio with noise/reverb added (see noise.py)
  cache/                              cached denoised audio and voiceprints
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

REPO = Path(__file__).resolve().parents[2]
BENCH = Path(__file__).resolve().parent
DATA = Path(os.getenv("BENCH_DATA", Path.home() / "projects" / "wisperflow-bench-data"))
SR = 16000

# Make the real app code importable (backend/app), so the benchmark tests what ships.
os.environ.setdefault("MODELS_DIR", str(REPO / "backend" / "models"))
os.environ.setdefault("DATA_DIR", str(DATA / "app-data"))
sys.path.insert(0, str(REPO / "backend"))

_TAG = re.compile(r"<[^>]*>|\[[^\]]*\]")
_WORD = re.compile(r"\w", re.UNICODE)


def is_speech(transcript: str) -> bool:
    """DiarBench labels some segments with only <noise>/<laugh> tags: those are not speech."""
    return bool(_WORD.search(_TAG.sub("", transcript or "")))


def sets() -> dict[str, list[str]]:
    return json.loads((BENCH / "sets.json").read_text())


def audio_path(sample_id: str, condition: str = "clean") -> Path:
    if condition == "clean":
        return DATA / "clean" / f"{sample_id}.wav"
    return DATA / "noisy" / condition / f"{sample_id}.wav"


def load_audio(sample_id: str, condition: str = "clean") -> np.ndarray:
    x, sr = sf.read(audio_path(sample_id, condition), dtype="float32")
    assert sr == SR, sr
    return x


def load_ref(sample_id: str) -> list[tuple[float, float, str]]:
    meta = json.loads((DATA / "clean" / f"{sample_id}.json").read_text())
    return [(s["start"], s["end"], s["speaker"]) for s in meta["turns"]]


def load_meta(sample_id: str) -> dict:
    return json.loads((DATA / "clean" / f"{sample_id}.json").read_text())
