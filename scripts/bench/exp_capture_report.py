"""Tables from exp_capture.py's per-recording rows: wrong name / DER / count±1 per front-end x condition, and a
paired bootstrap (resampling recordings) of the wrong-name difference against the unprocessed baseline.

  python exp_capture_report.py [--set dev] [--fe ns1,ns2] [--base none]
"""
from __future__ import annotations

import argparse
import json

import numpy as np

import common

CONDS = ["clean", "noise10", "noise5", "noise0", "babble5", "hall"]


def load(set_: str, tag: str) -> dict:
    rows: dict = {}
    for line in (common.DATA / "cache" / "exp_capture" / f"{set_}-{tag}.jsonl").read_text().splitlines():
        r = json.loads(line)
        rows.setdefault((r["fe"], r["use"]), {}).setdefault(r["cond"], {})[r["sid"]] = r
    return rows


def agg(rs: list[dict]) -> tuple[float, float, float]:
    ref = sum(r["ref"] for r in rs)
    return (100 * sum(r["conf1"] for r in rs) / ref, 100 * sum(r["miss"] + r["fa"] + r["conf"] for r in rs) / ref,
            100 * float(np.mean([abs(r["n_hyp"] - r["n_ref"]) <= 1 for r in rs])))


def boot(a: dict, b: dict, n: int = 2000) -> tuple[float, float, float]:
    """Wrong-name difference a - b (points) with a 90% interval, resampling recordings."""
    ids = sorted(set(a) & set(b))
    A = np.array([[a[i]["conf1"], a[i]["ref"]] for i in ids])
    B = np.array([[b[i]["conf1"], b[i]["ref"]] for i in ids])
    rng = np.random.default_rng(0)
    d = []
    for _ in range(n):
        k = rng.integers(0, len(ids), len(ids))
        d.append(100 * (A[k, 0].sum() / A[k, 1].sum() - B[k, 0].sum() / B[k, 1].sum()))
    return (100 * (A[:, 0].sum() / A[:, 1].sum() - B[:, 0].sum() / B[:, 1].sum()),
            float(np.percentile(d, 5)), float(np.percentile(d, 95)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--fe", default="")
    ap.add_argument("--base", default="none")
    ap.add_argument("--tag", default="", help="app pipeline version (default: the current backend/app code)")
    a = ap.parse_args()
    import exp_capture
    rows = load(a.set, a.tag or exp_capture.TAG)
    want = a.fe.split(",") if a.fe else None
    n_full = len(common.sets()[a.set])
    print(f"## {a.set}: wrong name / DER / count±1 (%), then wrong-name change vs '{a.base}' [90% interval]\n")
    print("| front-end | use | " + " | ".join(CONDS) + " |")
    print("|---|---|" + "---|" * len(CONDS))
    lines2 = []
    for (fe, use), by in rows.items():
        if want and fe not in want:
            continue
        base = rows.get(((fe.split(":")[0] + ":" if ":" in fe else "") + a.base, "all"), rows.get((a.base, "all"), {}))
        cells, cells2, pooled_a, pooled_b = [], [], {}, {}
        for c in CONDS:
            rs = by.get(c, {})
            if len(rs) < n_full:
                cells.append("–")
                cells2.append("–")
                continue
            w, der, cnt = agg(list(rs.values()))
            cells.append(f"{w:.1f} / {der:.1f} / {cnt:.0f}")
            if base.get(c) and len(base[c]) == n_full and base is not by:
                d, lo, hi = boot(rs, base[c])
                cells2.append(f"{d:+.1f} [{lo:+.1f}, {hi:+.1f}]")
                for i in rs:  # pool conditions per recording (same recording resampled together)
                    pooled_a.setdefault(i, []).append(rs[i])
                    pooled_b.setdefault(i, []).append(base[c][i])
            else:
                cells2.append("–")
        print(f"| {fe} | {use} | " + " | ".join(cells) + " |")
        if pooled_a:
            pa = {i: {"conf1": sum(r["conf1"] for r in v), "ref": sum(r["ref"] for r in v)} for i, v in pooled_a.items()}
            pb = {i: {"conf1": sum(r["conf1"] for r in v), "ref": sum(r["ref"] for r in v)} for i, v in pooled_b.items()}
            d, lo, hi = boot(pa, pb)
            lines2.append(f"| {fe} | {use} | " + " | ".join(cells2) + f" | {d:+.1f} [{lo:+.1f}, {hi:+.1f}] |")
    print(f"\n### wrong-name change vs '{a.base}' (points; negative = better)\n")
    print("| front-end | use | " + " | ".join(CONDS) + " | all run conditions pooled |")
    print("|---|---|" + "---|" * (len(CONDS) + 1))
    print("\n".join(lines2))


if __name__ == "__main__":
    main()
