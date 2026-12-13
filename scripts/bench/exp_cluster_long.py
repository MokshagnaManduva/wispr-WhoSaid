"""Length check: baseline vs candidates on pseudo-long recordings (several dev recordings back to back).

  python exp_cluster_long.py [--set dev] [--group 4]
"""
import argparse
import json

import common
import exp_cluster as E

W = lambda th, pw: {"noisy_o": {"linkage": "ward", "ward_ref": 120.0, "ward_pow": pw}, "noisy_th": th}  # noqa: E731
VARIANTS = [("baseline (app)", {}),
            ("Ward 2.8 fixed, noisy", {"noisy_o": {"linkage": "ward"}, "noisy_th": 2.8}),
            ("Ward 2.8 x (n/120)^0.25, noisy", W(2.8, 0.25)),
            ("Ward 2.8 x (n/120)^0.5, noisy", W(2.8, 0.5)),
            ("Ward 2.4 x (n/120)^0.25, noisy", W(2.4, 0.25)),
            ("Ward 3.2 x (n/120)^0.25, noisy", W(3.2, 0.25))]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--group", default="2,4")
    a = ap.parse_args()
    ids = common.sets()[a.set]
    rows = []
    for g in [int(x) for x in a.group.split(",")]:
        print(f"== {g} recordings back to back ({len(ids)//g} pseudo-recordings): wrong name / DER / count±1 %")
        print(f"{'variant':36s} " + " ".join(f"{c:>13s}" for c in E.CONDS))
        for label, o in VARIANTS:
            res = {c: E.evaluate_long(ids, c, o, g) for c in E.CONDS}
            print(f"{label:36s} " + " ".join(f"{r.wrong:4.1f}/{r.der:4.1f}/{int(round(100*r.cnt)):3d}"
                                              for r in res.values()), flush=True)
            rows.append({"group": g, "label": label,
                         "res": {c: [round(r.wrong, 1), round(r.der, 1), r.cnt] for c, r in res.items()}})
    (E.CACHE / "results").mkdir(parents=True, exist_ok=True)
    (E.CACHE / "results" / f"{a.set}_long.json").write_text(json.dumps(rows, indent=1))
