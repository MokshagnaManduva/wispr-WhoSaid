"""DiariZen (BUT Speech@FIT): WavLM + Conformer end-to-end segmentation with VBx clustering.
Code MIT, weights CC BY-NC 4.0, so this is a research reference only (not shippable in WhoSaid).

  $BENCH_DATA/.venv-dz/bin/python run_diarizen.py --model BUT-FIT/diarizen-wavlm-large-s80-md-v2 --cond clean
"""
from __future__ import annotations

import argparse
import tempfile
import time
from pathlib import Path

import soundfile as sf

import ext_common as ec


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--cond", default="clean")
    ap.add_argument("--fe", default="A0")
    ap.add_argument("--model", default="BUT-FIT/diarizen-wavlm-large-s80-md-v2")
    ap.add_argument("--device", default="mps", help="mps = Apple GPU, cpu for speed numbers")
    a = ap.parse_args()
    import torch
    from diarizen.pipelines.inference import DiariZenPipeline
    torch.set_num_threads(int(__import__("os").getenv("THREADS", "4")))
    pipe = DiariZenPipeline.from_pretrained(a.model)
    pipe.to(torch.device(a.device))
    audio_s = t_s = 0.0
    for sid, cond, fe in ec.items(a.set, a.cond, a.fe):
        out = ec.out_path("B4", sid, cond, fe)
        if out.exists():
            continue
        x = ec.load(sid, cond, fe)
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / f"{sid}.wav"
            sf.write(wav, x, 16000)
            t0 = time.perf_counter()
            res = pipe(str(wav), sess_name=sid)
            t_s += time.perf_counter() - t0
        turns = [(turn.start, turn.end, spk) for turn, _, spk in res.itertracks(yield_label=True)]
        ec.save(out, turns)
        audio_s += len(x) / 16000
        print(sid, cond, len(turns), f"rtf {t_s / audio_s:.3f}", flush=True)


if __name__ == "__main__":
    main()
