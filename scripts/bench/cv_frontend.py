"""ClearerVoice-Studio denoisers (Apache-2.0), run in their own venv because the package pins old dependencies.

  $BENCH_DATA/.venv-cv/bin/python cv_frontend.py --model FRCRN_SE_16K --tag A5f --cond clean,noise5,babble5,hall

Writes the same cache files run.py reads (cache/fe/<tag>/<cond>/<sample>.npy), so afterwards
`run.py --frontend A5f` uses them. 48 kHz models are fed 16 kHz audio upsampled and the output is downsampled.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf

DATA = Path(os.getenv("BENCH_DATA", Path.home() / "projects" / "wisperflow-bench-data"))
BENCH = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)   # FRCRN_SE_16K | MossFormerGAN_SE_16K | MossFormer2_SE_48K
    ap.add_argument("--tag", required=True)
    ap.add_argument("--cond", default="clean")
    ap.add_argument("--set", default="dev")
    a = ap.parse_args()
    from clearvoice import ClearVoice
    os.chdir(DATA)  # ClearerVoice downloads its models into ./checkpoints: keep them out of the repo
    cv = ClearVoice(task="speech_enhancement", model_names=[a.model])
    ids = [i for s in a.set.split(",") for i in json.loads((BENCH / "sets.json").read_text())[s]]
    sr_model = 48000 if "48K" in a.model else 16000
    total_audio, total_time = 0.0, 0.0
    for cond in a.cond.split(","):
        out_dir = DATA / "cache" / "fe" / a.tag / cond
        out_dir.mkdir(parents=True, exist_ok=True)
        for sid in ids:
            out = out_dir / f"{sid}.npy"
            if out.exists():
                continue
            src = DATA / ("clean" if cond == "clean" else f"noisy/{cond}") / f"{sid}.wav"
            x, sr = sf.read(src, dtype="float32")
            with tempfile.TemporaryDirectory() as tmp:
                inp = Path(tmp) / "in.wav"
                if sr_model != sr:
                    from scipy.signal import resample_poly
                    sf.write(inp, resample_poly(x, sr_model // sr, 1).astype(np.float32), sr_model)
                else:
                    sf.write(inp, x, sr)
                t0 = time.perf_counter()
                y = cv(input_path=str(inp), online_write=False)
                total_time += time.perf_counter() - t0
            y = np.asarray(y, dtype=np.float32).reshape(-1)
            if sr_model != sr:
                from scipy.signal import resample_poly
                y = resample_poly(y, 1, sr_model // sr).astype(np.float32)
            y = np.pad(y, (0, max(0, len(x) - len(y))))[:len(x)]
            np.save(out, y)
            total_audio += len(x) / sr
        print(cond, "done", f"rtf {total_time / max(total_audio, 1e-9):.3f}", flush=True)


if __name__ == "__main__":
    main()
