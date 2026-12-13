"""Helpers for runners that live in other venvs: which files to process and where to write hypotheses."""
from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import soundfile as sf

DATA = Path(os.getenv("BENCH_DATA", Path.home() / "projects" / "wisperflow-bench-data"))
BENCH = Path(__file__).resolve().parent


def items(set_names: str, conds: str, fe: str = "A0"):
    """Yield (sample_id, cond, audio float32 16 kHz, output path) for every file not done yet."""
    sets = json.loads((BENCH / "sets.json").read_text())
    for cond in conds.split(","):
        for s in set_names.split(","):
            for sid in sets[s]:
                yield sid, cond, fe


def load(sid: str, cond: str, fe: str) -> np.ndarray:
    if fe != "A0":
        return np.load(DATA / "cache" / "fe" / fe / cond / f"{sid}.npy")
    path = DATA / ("clean" if cond == "clean" else f"noisy/{cond}") / f"{sid}.wav"
    return sf.read(path, dtype="float32")[0]


def out_path(name: str, sid: str, cond: str, fe: str) -> Path:
    p = DATA / "cache" / "hyp" / name / fe / cond / f"{sid}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def save(p: Path, turns) -> None:
    p.write_text(json.dumps([[round(float(a), 3), round(float(b), 3), str(l)] for a, b, l in turns]))
