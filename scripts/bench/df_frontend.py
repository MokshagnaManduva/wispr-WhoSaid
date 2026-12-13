"""DeepFilterNet3 (MIT/Apache-2.0), run in its own venv (needs torch 2.3).

  $BENCH_DATA/.venv-df/bin/python df_frontend.py --cond clean,noise5,babble5,hall

Writes cache/fe/A3/<cond>/<sample>.npy for run.py. DeepFilterNet works at 48 kHz: upsample in, downsample out.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from scipy.signal import resample_poly

DATA = Path(os.getenv("BENCH_DATA", Path.home() / "projects" / "wisperflow-bench-data"))
BENCH = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", default="clean")
    ap.add_argument("--set", default="dev")
    ap.add_argument("--atten", type=float, default=0.0, help="attenuation limit dB (0 = none)")
    a = ap.parse_args()
    from df.enhance import enhance, init_df
    torch.set_num_threads(4)
    model, state, _ = init_df()
    tag = "A3" if not a.atten else f"A3_fe_att{a.atten}"
    ids = [i for s in a.set.split(",") for i in json.loads((BENCH / "sets.json").read_text())[s]]
    for cond in a.cond.split(","):
        out_dir = DATA / "cache" / "fe" / tag / cond
        out_dir.mkdir(parents=True, exist_ok=True)
        audio_s, t_s = 0.0, 0.0
        for sid in ids:
            out = out_dir / f"{sid}.npy"
            if out.exists():
                continue
            src = DATA / ("clean" if cond == "clean" else f"noisy/{cond}") / f"{sid}.wav"
            x, sr = sf.read(src, dtype="float32")
            x48 = torch.from_numpy(resample_poly(x, 3, 1).astype(np.float32))[None]
            t0 = time.perf_counter()
            y48 = enhance(model, state, x48, atten_lim_db=a.atten or None)
            t_s += time.perf_counter() - t0
            y = resample_poly(y48[0].numpy(), 1, 3).astype(np.float32)
            np.save(out, np.pad(y, (0, max(0, len(x) - len(y))))[:len(x)])
            audio_s += len(x) / sr
        print(cond, "done", f"rtf {t_s / max(audio_s, 1e-9):.3f}", flush=True)


if __name__ == "__main__":
    main()
