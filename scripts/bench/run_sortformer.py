"""NVIDIA Streaming Sortformer 4spk v2.1 (NVIDIA Open Model License) via NeMo, in its own venv.

  $BENCH_DATA/.venv-nemo/bin/python run_sortformer.py --cond clean,noise5,babble5,hall [--fe A1]

End-to-end: one model does speech detection, overlap and who-is-who, but for at most 4 speakers.
Uses the model card's high-latency streaming settings (best accuracy).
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
    ap.add_argument("--device", default="mps", help="mps = Apple GPU, cpu for speed numbers")
    a = ap.parse_args()
    import torch
    from nemo.collections.asr.models import SortformerEncLabelModel
    torch.set_num_threads(4)
    m = SortformerEncLabelModel.from_pretrained("nvidia/diar_streaming_sortformer_4spk-v2.1", map_location="cpu")
    m = m.to(a.device)
    m.eval()
    sm = m.sortformer_modules
    sm.chunk_len, sm.chunk_right_context, sm.fifo_len, sm.spkcache_update_period, sm.spkcache_len = 340, 40, 40, 300, 188
    audio_s = t_s = 0.0
    for sid, cond, fe in ec.items(a.set, a.cond, a.fe):
        out = ec.out_path("B5", sid, cond, fe)
        if out.exists():
            continue
        x = ec.load(sid, cond, fe)
        with tempfile.TemporaryDirectory() as tmp:
            wav = Path(tmp) / f"{sid}.wav"
            sf.write(wav, x, 16000)
            t0 = time.perf_counter()
            with torch.inference_mode():
                res = m.diarize(audio=[str(wav)], batch_size=1, verbose=False)
            t_s += time.perf_counter() - t0
        turns = []
        for line in res[0]:
            s, e, spk = str(line).split()[:3]
            turns.append((float(s), float(e), spk))
        ec.save(out, turns)
        audio_s += len(x) / 16000
        print(sid, cond, len(turns), f"rtf {t_s / audio_s:.3f}", flush=True)


if __name__ == "__main__":
    main()
