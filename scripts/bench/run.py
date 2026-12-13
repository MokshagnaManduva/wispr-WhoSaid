"""Run one or more systems over a benchmark set and print/save the scores.

  python run.py --frontend A0 --seg B0                      # baseline on dev, clean audio
  python run.py --frontend A0,A1 --seg B0 --cond clean,babble5
  python run.py --seg B1 --grid ov_on=0.5,0.6 --grid min_ov=0.2,0.4
  python run.py --set test ...

Results are appended to results/<set>.csv (one row per system x condition) and printed as a table.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import resource
import sys
import time
from pathlib import Path

import numpy as np

import common
import systems
from score import Score, score

RESULTS = common.BENCH / "results"


def parse_grid(items: list[str]) -> list[dict]:
    axes = []
    for it in items:
        k, vs = it.split("=", 1)
        vals = []
        for v in vs.split(","):
            try:
                vals.append(float(v))
            except ValueError:
                vals.append(v)
        axes.append([(k, v) for v in vals])
    return [dict(c) for c in itertools.product(*axes)] if axes else [{}]


def frontend_audio(fe: str, sid: str, cond: str, params: dict) -> np.ndarray:
    """Cached front-end output (denoising can be slow)."""
    x = common.load_audio(sid, cond)
    if fe == "A0":
        return x
    keys = sorted((k, v) for k, v in params.items() if k.startswith("fe_") and k != "fe_use")
    tag = fe + "".join(f"_{k}{v}" for k, v in keys)
    path = common.DATA / "cache" / "fe" / tag / cond / f"{sid}.npy"
    if path.exists():
        return np.load(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    y = systems.FRONTENDS[fe](x, **params).astype(np.float32)
    np.save(path, y)
    return y


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--frontend", default="A0")
    ap.add_argument("--seg", default="B0")
    ap.add_argument("--cond", default="clean")
    ap.add_argument("--grid", action="append", default=[])
    ap.add_argument("--only", default="", help="comma-separated sample ids (debugging)")
    ap.add_argument("--per-file", action="store_true")
    a = ap.parse_args()

    ids = a.only.split(",") if a.only else common.sets()[a.set]
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{a.set}.csv"
    new = not out.exists()
    rows = []
    for fe, seg, cond, params in itertools.product(a.frontend.split(","), a.seg.split(","), a.cond.split(","),
                                                   parse_grid(a.grid)):
        total, audio_s, fe_s, seg_s, count_ok = None, 0.0, 0.0, 0.0, 0
        for sid in ids:
            meta = common.load_meta(sid)
            t0 = time.perf_counter()
            x = frontend_audio(fe, sid, cond, params)
            t1 = time.perf_counter()
            hyp = systems.SEGMENTERS[seg](x, _sid=sid, _cond=cond, _fe=fe,
                                          _x0=common.load_audio(sid, cond) if fe != "A0" else x, **params)
            t2 = time.perf_counter()
            s = score(common.load_ref(sid), hyp, meta["duration"])
            total = s if total is None else total + s
            audio_s += meta["duration"]
            fe_s += t1 - t0
            seg_s += t2 - t1
            count_ok += abs(s.n_hyp - s.n_ref) <= 1
            if a.per_file:
                print(f"  {sid:12s} {meta['dataset_type']:11s} ref {s.n_ref} hyp {s.n_hyp}  DER {100*s.der:5.1f}"
                      f"  miss {s.pct(s.miss):5.1f} fa {s.pct(s.fa):4.1f} conf {s.pct(s.conf):5.1f}  ovF1 {s.ov_f1:.2f}",
                      flush=True)
        ptxt = " ".join(f"{k}={v}" for k, v in params.items())
        row = {"time": time.strftime("%Y-%m-%d %H:%M"), "frontend": fe, "seg": seg, "cond": cond, "params": ptxt,
               "DER": round(100 * total.der, 2), "miss": round(total.pct(total.miss), 2),
               "fa": round(total.pct(total.fa), 2), "conf": round(total.pct(total.conf), 2),
               "conf1": round(total.pct(total.conf1), 2),
               "ov_P": round(total.ov_p, 3), "ov_R": round(total.ov_r, 3), "ov_F1": round(total.ov_f1, 3),
               "count_pm1": round(count_ok / len(ids), 3), "rtf_seg": round(seg_s / audio_s, 4),
               "rtf_fe": round(fe_s / audio_s, 4),
               "peak_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 0), "n": len(ids)}
        rows.append(row)
        print(f"{fe:4s} {seg:4s} {cond:10s} {ptxt:32s} DER {row['DER']:5.1f}  miss {row['miss']:5.1f}  "
              f"fa {row['fa']:4.1f}  conf {row['conf']:5.1f} (main {row['conf1']:5.1f})  ovP/R/F1 {row['ov_P']:.2f}/{row['ov_R']:.2f}/"
              f"{row['ov_F1']:.2f}  count±1 {row['count_pm1']:.2f}  rtf {row['rtf_seg']:.3f}", flush=True)
        if not a.only:
            if not new and out.read_text().split("\n", 1)[0] != ",".join(row):
                out.rename(out.with_name(f"{out.stem}-{time.strftime('%H%M%S')}.csv"))  # columns changed
                new = True
            with out.open("a", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(row))
                if new:
                    w.writeheader()
                    new = False
                w.writerow(row)


if __name__ == "__main__":
    sys.exit(main())
