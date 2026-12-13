"""Ward-style clustering in noisy rooms across recording lengths: full dev recordings, their first 30 / 60 s,
and 2 or 4 recordings back to back. Prints the wrong-name rate averaged over the five noisy conditions and
(babble, hall) for each regime.

  python exp_cluster_ward.py [--set dev]
"""
import argparse
import json

import common
import exp_cluster as E

NOISY = [c for c in E.CONDS if c != "clean"]


def variants():
    v = [("baseline (app)", {})]
    for pw in (0.0, 0.25):
        for th in (2.4, 2.8, 3.2):
            v.append((f"Ward cut {th} x (n/120)^{pw}", {"noisy_o": {"linkage": "ward", "ward_ref": 120.0, "ward_pow": pw},
                                                         "noisy_th": th}))
    for cap in (20, 30, 40, 60):
        for th in (2.0, 2.2, 2.4, 2.6, 2.8, 3.0):
            v.append((f"capped Ward cap {cap} cut {th}", {"noisy_o": {"linkage": f"wardcap{cap}"}, "noisy_th": th}))
    return v


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    a = ap.parse_args()
    ids = common.sets()[a.set]
    regimes = [("full", None, 1), ("30s", 30.0, 1), ("60s", 60.0, 1), ("x2", None, 2), ("x4", None, 4)]
    print(f"{'variant (noisy rooms only)':34s} " + " ".join(f"{r[0]:>16s}" for r in regimes)
          + "   (noisy-avg wrong name; babble/hall)")
    rows = []
    for label, o in variants():
        cells, row = [], {"label": label}
        for name, clip, grp in regimes:
            oo = dict(o, _clip=clip)
            if grp == 1:
                res = {c: E.evaluate(ids, c, oo) for c in NOISY}
            else:
                res = {c: E.evaluate_long(ids, c, oo, grp) for c in NOISY}
            avg = sum(r.wrong for r in res.values()) / len(res)
            cells.append(f"{avg:4.1f} ({res['babble5'].wrong:4.1f}/{res['hall'].wrong:4.1f})")
            row[name] = {c: [round(r.wrong, 1), round(r.der, 1), r.cnt] for c, r in res.items()}
            row[name]["avg"] = round(avg, 1)
        rows.append(row)
        print(f"{label:34s} " + " ".join(f"{c:>16s}" for c in cells), flush=True)
    (E.CACHE / "results").mkdir(parents=True, exist_ok=True)
    (E.CACHE / "results" / f"{a.set}_ward.json").write_text(json.dumps(rows, indent=1))
