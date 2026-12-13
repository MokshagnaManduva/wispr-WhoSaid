"""Pick fixed dev/test sets from Indic DiarBench and extract them as 16 kHz WAV + reference turns.

Download first (about 2.3 GB, CC BY 4.0, no token needed):
  mkdir -p $BENCH_DATA/diarbench/{Hindi,Telugu}
  curl -L -o $BENCH_DATA/diarbench/Hindi/test.parquet \
    https://huggingface.co/datasets/sarvamai/indic-diarbench/resolve/main/Hindi/test-00000-of-00001.parquet
  (same for Telugu)

Selection (deterministic): samples up to 240 s, dev and test never share a source recording
(chunks of one recording share speakers). Per language, dev = 4 near-field + 3 far-field + 3 in-the-wild,
test = 2 + 2 + 1. The rest of the data is used only to make babble noise (noise.py).
"""
from __future__ import annotations

import io
import json
import random
import subprocess

import numpy as np
import pyarrow.parquet as pq
import soundfile as sf

from common import BENCH, DATA, SR, is_speech

PLAN = {"Near field": (4, 2), "Far field": (3, 2), "In the wild": (3, 1)}
MAX_SECONDS = 240


def decode(raw: bytes) -> np.ndarray:
    try:
        x, sr = sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
        x = x.mean(axis=1)
        if sr == SR:
            return x
    except Exception:
        pass
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", "pipe:0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"],
                         input=raw, capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32).copy()


def resample(x: np.ndarray, sr: int) -> np.ndarray:
    from scipy.signal import resample_poly
    from math import gcd
    g = gcd(sr, SR)
    return resample_poly(x, SR // g, sr // g).astype(np.float32)


def load_any(raw: bytes) -> np.ndarray:
    x, sr = sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    return x if sr == SR else resample(x, sr)


def main() -> None:
    rng = random.Random(7)
    chosen = {"dev": [], "test": [], "pool": []}
    rows_by_id = {}
    for lang in ("Hindi", "Telugu"):
        meta = pq.read_table(DATA / "diarbench" / lang / "test.parquet",
                             columns=["sample_id", "recording_id", "dataset_type", "duration_seconds"]).to_pylist()
        meta.sort(key=lambda r: r["sample_id"])
        short = [r for r in meta if r["duration_seconds"] <= MAX_SECONDS]
        used_recs: dict[str, str] = {}
        for split_idx, split in enumerate(("dev", "test")):
            for kind, counts in PLAN.items():
                cands = [r for r in short if r["dataset_type"] == kind
                         and used_recs.get(r["recording_id"], split) == split
                         and r["sample_id"] not in chosen["dev"] + chosen["test"]]
                rng.shuffle(cands)
                picked, recs_here = [], set()
                for r in cands:
                    if len(picked) == counts[split_idx]:
                        break
                    if r["recording_id"] in recs_here:  # spread over recordings
                        continue
                    picked.append(r)
                    recs_here.add(r["recording_id"])
                for r in picked:
                    used_recs[r["recording_id"]] = split
                    chosen[split].append(r["sample_id"])
        taken = set(used_recs)
        chosen["pool"] += [r["sample_id"] for r in meta if r["recording_id"] not in taken][:40]
        for r in meta:
            rows_by_id[r["sample_id"]] = lang

    out = DATA / "clean"
    out.mkdir(parents=True, exist_ok=True)
    pool_dir = DATA / "pool"
    pool_dir.mkdir(parents=True, exist_ok=True)
    wanted = set(chosen["dev"] + chosen["test"] + chosen["pool"])
    for lang in ("Hindi", "Telugu"):
        pf = pq.ParquetFile(DATA / "diarbench" / lang / "test.parquet")
        for batch in pf.iter_batches(batch_size=4):
            for r in batch.to_pylist():
                sid = r["sample_id"]
                if sid not in wanted:
                    continue
                x = load_any(r["audio"]["bytes"])
                turns = [{"start": round(s["start_time"], 3), "end": round(s["end_time"], 3), "speaker": s["speaker_id"]}
                         for s in r["annotated_transcript"] if is_speech(s["transcript"]) and s["end_time"] > s["start_time"]]
                if sid in chosen["pool"]:
                    sf.write(pool_dir / f"{sid}.wav", x, SR)
                    (pool_dir / f"{sid}.json").write_text(json.dumps({"turns": turns}))
                    continue
                sf.write(out / f"{sid}.wav", x, SR)
                (out / f"{sid}.json").write_text(json.dumps({
                    "sample_id": sid, "recording_id": r["recording_id"], "language": lang,
                    "dataset_type": r["dataset_type"], "num_speakers": len({t["speaker"] for t in turns}),
                    "duration": round(len(x) / SR, 2), "turns": turns,
                }, ensure_ascii=False))
                print(sid, r["dataset_type"], len({t["speaker"] for t in turns}), round(len(x) / SR, 1))
    (BENCH / "sets.json").write_text(json.dumps({"dev": chosen["dev"], "test": chosen["test"]}, indent=1) + "\n")
    print("dev", len(chosen["dev"]), "test", len(chosen["test"]), "pool", len(chosen["pool"]))


if __name__ == "__main__":
    main()
