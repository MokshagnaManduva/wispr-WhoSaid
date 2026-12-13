"""pyannote speaker-diarization-community-1 (CC BY 4.0; gated on Hugging Face, so the download needs a token
from an account that accepted the model's terms). Runs on the Apple GPU (mps) by default.

  HF_TOKEN=hf_xxx $BENCH_DATA/.venv/bin/python run_community1.py --cond clean,noise5,babble5,hall

Writes two systems: B3 (regular output, overlapped speech included) and B3x (exclusive: one speaker at a time).
"""
from __future__ import annotations

import argparse
import os
import time

import ext_common as ec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--cond", default="clean")
    ap.add_argument("--fe", default="A0")
    ap.add_argument("--device", default="mps")
    a = ap.parse_args()
    import torch
    from pyannote.audio import Pipeline
    pipe = Pipeline.from_pretrained("pyannote/speaker-diarization-community-1", token=os.environ["HF_TOKEN"])
    pipe.to(torch.device(a.device))
    audio_s = t_s = 0.0
    for sid, cond, fe in ec.items(a.set, a.cond, a.fe):
        out, outx = ec.out_path("B3", sid, cond, fe), ec.out_path("B3x", sid, cond, fe)
        if out.exists() and outx.exists():
            continue
        x = ec.load(sid, cond, fe)
        t0 = time.perf_counter()
        res = pipe({"waveform": torch.from_numpy(x)[None], "sample_rate": 16000})
        t_s += time.perf_counter() - t0
        ec.save(out, [(t.start, t.end, s) for t, _, s in res.speaker_diarization.itertracks(yield_label=True)])
        ec.save(outx, [(t.start, t.end, s) for t, _, s in res.exclusive_speaker_diarization.itertracks(yield_label=True)])
        audio_s += len(x) / 16000
        print(sid, cond, f"rtf {t_s / audio_s:.3f}", flush=True)


if __name__ == "__main__":
    main()
