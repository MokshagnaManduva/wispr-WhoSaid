"""Runner for the clustering-robustness experiment (see exp_cluster.py).

  python exp_cluster_run.py pre w2.0_h1.0 [--set dev]     # compute + cache window prints for a setting
  python exp_cluster_run.py check                         # default options == the app?
  python exp_cluster_run.py exp <group> [--set dev]       # run a group of variants on all six conditions
  python exp_cluster_run.py list
"""
from __future__ import annotations

import argparse
import json
import sys
import time

import exp_cluster as E
from exp_cluster import PCfg

PCS = {
    "base": PCfg(),
    "w2.0_h1.0": PCfg(win=2.0, hop=1.0),
    "w2.0_h0.75": PCfg(win=2.0, hop=0.75),
    "w2.5_h1.25": PCfg(win=2.5, hop=1.25),
    "w3.0_h1.5": PCfg(win=3.0, hop=1.5),
    "w3.0_h0.75": PCfg(win=3.0, hop=0.75),
    "v0.6": PCfg(vad_th=0.6),
    "v0.7": PCfg(vad_th=0.7),
    "v0.8": PCfg(vad_th=0.8),
    "ms0.5": PCfg(vad_min_speech=0.5),
    "v0.7_ms0.5": PCfg(vad_th=0.7, vad_min_speech=0.5),
    "tta0.25": PCfg(tta=0.25),
}


WARDCAP = {5: (1.6, 1.8, 2.0, 2.2), 10: (2.0, 2.3, 2.6, 2.9), 20: (2.4, 2.8, 3.2)}


def groups() -> dict:
    g: dict = {}
    P = PCS
    g["base"] = [("baseline (app)", {})]
    g["win"] = [("baseline (app)", {})]
    for t in ("w2.0_h1.0", "w2.0_h0.75", "w2.5_h1.25", "w3.0_h1.5", "w3.0_h0.75"):
        g["win"].append((f"{t} noisy only", {"noisy_pc": P[t]}))
        g["win"].append((f"{t} all rooms", {"pc": P[t]}))
    g["quality"] = [("baseline (app)", {})]
    for p in (1.0, 2.0):
        g["quality"].append((f"centroid weight q^{p:g} all", {"qw": p}))
        g["quality"].append((f"centroid weight q^{p:g} noisy", {"noisy_o": {"qw": p}}))
    for d in (0.1, 0.2, 0.3):
        g["quality"].append((f"worst {int(d*100)}% out of clustering, noisy", {"noisy_o": {"qdrop": d}}))
        g["quality"].append((f"worst {int(d*100)}% out + out of centroids, noisy", {"noisy_o": {"qdrop": d, "keep_out": 1}}))
    g["quality"].append(("worst 20% out of clustering, all", {"qdrop": 0.2}))
    for db in (3.0, 6.0):
        g["quality"].append((f"local SNR < {db:g} dB out, noisy", {"noisy_o": {"qdrop_db": db}}))
        g["quality"].append((f"local SNR < {db:g} dB out + out of centroids, noisy", {"noisy_o": {"qdrop_db": db, "keep_out": 1}}))
    g["quality"].append(("windows < 1.5 s out of clustering, all", {"short_out": 1.5}))
    g["quality"].append(("windows < 1.5 s out of clustering, noisy", {"noisy_o": {"short_out": 1.5}}))
    g["vad"] = [("baseline (app)", {})]
    for t in ("v0.6", "v0.7", "v0.8", "ms0.5", "v0.7_ms0.5"):
        g["vad"].append((f"VAD {t} noisy only", {"noisy_pc": P[t]}))
    for t in ("v0.6", "v0.7"):
        g["vad"].append((f"VAD {t} all rooms", {"pc": P[t]}))
    g["linkage"] = [("baseline (app)", {})]
    for th in (0.10, 0.15, 0.20, 0.25):
        g["linkage"].append((f"complete linkage {th:.2f} (noisy {th-0.05:.2f})",
                             {"linkage": "complete", "th": th, "noisy_th": th - 0.05}))
    for th in (2.0, 2.5, 3.0, 3.5, 4.0):
        g["linkage"].append((f"Ward linkage, distance {th:g}", {"linkage": "ward", "th": th, "noisy_th": th}))
    for th in (0.25, 0.30):
        g["linkage"].append((f"weighted (WPGMA) linkage {th:.2f} (noisy {th-0.05:.2f})",
                             {"linkage": "weighted", "th": th, "noisy_th": th - 0.05}))
    g["block"] = [("baseline (app)", {})]
    for blk in (10.0, 15.0, 20.0):
        for bth, bg in ((0.35, None), (0.45, None), (0.45, 0.40), (0.50, 0.35)):
            lab = f"two-pass: {blk:g} s blocks at {bth}, centroids at {'room th' if bg is None else bg}"
            g["block"].append((lab + ", noisy", {"noisy_o": {"block": blk, "block_th": bth, "block_g": bg}}))
    g["block"].append(("two-pass: 15 s blocks at 0.45, centroids at room th, all",
                       {"block": 15.0, "block_th": 0.45}))
    g["smooth"] = [("baseline (app)", {}), ("no smoothing", {"smooth": "none"})]
    for m in (3, 5):
        g["smooth"].append((f"median {m} all", {"smooth": "median", "median": m}))
        g["smooth"].append((f"median {m} noisy", {"noisy_o": {"smooth": "median", "median": m}}))
    for pen in (0.03, 0.06, 0.1, 0.15, 0.25):
        g["smooth"].append((f"Viterbi pen {pen} all", {"smooth": "viterbi", "pen": pen}))
        g["smooth"].append((f"Viterbi pen {pen} noisy", {"noisy_o": {"smooth": "viterbi", "pen": pen}}))
    for pen in (0.06, 0.1, 0.15):
        g["smooth"].append((f"Viterbi pen {pen} across gaps < 1 s, noisy",
                            {"noisy_o": {"smooth": "viterbi", "pen": pen, "cross_gap": 1.0}}))
    g["recluster"] = [("baseline (app)", {})]
    for m in (0.05, 0.1, 0.15, 0.2):
        g["recluster"].append((f"centroids from margin >= {m} windows, all", {"margin": m, "final_cent": 1}))
        g["recluster"].append((f"centroids from margin >= {m} windows, noisy", {"noisy_o": {"margin": m, "final_cent": 1}}))
    for r in (1, 6, 10):
        g["recluster"].append((f"{r} reassignment rounds (app: 3)", {"rounds": r}))
    g["consts"] = [("baseline (app)", {})]
    for cut in (10.0, 12.0, 14.0, 16.0, 18.0):
        for nth in (0.25, 0.30):
            for sh in (0.05, 0.08, 0.10):
                g["consts"].append((f"SNR cut {cut:g} / noisy th {nth} / min share {sh}",
                                    {"snr_cut": cut, "noisy_th": nth, "noisy_share": sh}))
    g["consts2"] = [("baseline (app)", {})]
    for nth in (0.20, 0.25, 0.30, 0.35):
        for sh in (0.03, 0.05, 0.08, 0.10, 0.15):
            g["consts2"].append((f"noisy th {nth} / min share {sh}", {"noisy_th": nth, "noisy_share": sh}))
    g["nbr"] = [("baseline (app)", {})]
    for a in (0.25, 0.5, 1.0):
        g["nbr"].append((f"neighbour blend {a} (free), all", {"nbr": a}))
        g["nbr"].append((f"neighbour blend {a} (free), noisy", {"noisy_o": {"nbr": a}}))
    g["ward2"] = [("baseline (app)", {})]
    for th in (2.6, 2.8, 3.0, 3.2):
        g["ward2"].append((f"Ward linkage, distance {th:g}, noisy only", {"noisy_o": {"linkage": "ward"}, "noisy_th": th}))
    g["frag"] = [("baseline (app)", {})]
    for mf in (0.05, 0.08, 0.10):
        g["frag"].append((f"noisy: clusters under {int(mf*100)}% reassigned before refinement (app 3%)",
                          {"noisy_o": {"min_frac": mf}}))
        g["frag"].append((f"noisy: same {int(mf*100)}% + drop under 8%", {"noisy_o": {"min_frac": mf}, "noisy_share": 0.08}))
    for fs in (0.08, 0.10, 0.15):
        for sim in (0.3, 0.4, 0.5, 0.6):
            g["frag"].append((f"noisy: fold voices under {int(fs*100)}% into a bigger one if sim >= {sim}",
                              {"frag_share": fs, "frag_sim": sim}))
    for sim in (0.4, 0.5):
        g["frag"].append((f"noisy: fold under 10% if sim >= {sim}, then drop under 8%",
                          {"frag_share": 0.10, "frag_sim": sim, "noisy_share": 0.08}))
    g["centroid"] = [("baseline (app)", {})]
    for th in (0.8, 0.9, 1.0, 1.1):
        g["centroid"].append((f"centroid linkage, distance {th:g}, noisy only",
                              {"noisy_o": {"linkage": "centroid"}, "noisy_th": th}))
    g["short"] = [("baseline (app), first 30 s", {"_clip": 30.0}),
                  ("Ward 2.8 noisy only, first 30 s", {"_clip": 30.0, "noisy_o": {"linkage": "ward"}, "noisy_th": 2.8}),
                  ("baseline (app), first 60 s", {"_clip": 60.0}),
                  ("Ward 2.8 noisy only, first 60 s", {"_clip": 60.0, "noisy_o": {"linkage": "ward"}, "noisy_th": 2.8})]
    g["wardn"] = []
    for clip in (None, 30.0, 60.0):
        ctag = "full" if clip is None else f"first {clip:g} s"
        g["wardn"].append((f"baseline (app), {ctag}", {"_clip": clip}))
        for th in (2.4, 2.8, 3.2):
            for pw in (0.5, 0.25):
                g["wardn"].append((f"Ward {th} x (n/120)^{pw} noisy only, {ctag}",
                                   {"_clip": clip, "noisy_o": {"linkage": "ward", "ward_ref": 120.0, "ward_pow": pw},
                                    "noisy_th": th}))
    g["wardcap"] = []
    for clip in (None, 30.0, 60.0):
        ctag = "full" if clip is None else f"first {clip:g} s"
        g["wardcap"].append((f"baseline (app), {ctag}", {"_clip": clip}))
        for cap, ths in WARDCAP.items():
            for th in ths:
                g["wardcap"].append((f"capped Ward cap {cap} cut {th}, noisy only, {ctag}",
                                     {"_clip": clip, "noisy_o": {"linkage": f"wardcap{cap}"}, "noisy_th": th}))
    W = {"linkage": "wardcap40"}
    g["combo"] = [("baseline (app)", {}),
                  ("capped Ward (cap 40, cut 2.6) in noisy rooms", {"noisy_o": dict(W), "noisy_th": 2.6}),
                  ("capped Ward in all rooms", dict(W, th=2.6, noisy_th=2.6)),
                  ("capped Ward all rooms, cut 2.4", dict(W, th=2.4, noisy_th=2.4)),
                  ("capped Ward all rooms, cut 2.8", dict(W, th=2.8, noisy_th=2.8)),
                  ("capped Ward noisy, SNR cut 12", {"noisy_o": dict(W), "noisy_th": 2.6, "snr_cut": 12.0}),
                  ("capped Ward noisy, SNR cut 16", {"noisy_o": dict(W), "noisy_th": 2.6, "snr_cut": 16.0}),
                  ("capped Ward noisy, SNR cut 18", {"noisy_o": dict(W), "noisy_th": 2.6, "snr_cut": 18.0}),
                  ("capped Ward noisy + worst 10% out of clustering", {"noisy_o": dict(W, qdrop=0.1), "noisy_th": 2.6}),
                  ("capped Ward noisy + worst 20% out of clustering", {"noisy_o": dict(W, qdrop=0.2), "noisy_th": 2.6}),
                  ("capped Ward noisy + local SNR < 3 dB out", {"noisy_o": dict(W, qdrop_db=3.0), "noisy_th": 2.6}),
                  ("capped Ward noisy + clusters < 5% reassigned", {"noisy_o": dict(W, min_frac=0.05), "noisy_th": 2.6}),
                  ("capped Ward noisy + min share 0.03", {"noisy_o": dict(W), "noisy_th": 2.6, "noisy_share": 0.03}),
                  ("capped Ward noisy + min share 0.08", {"noisy_o": dict(W), "noisy_th": 2.6, "noisy_share": 0.08}),
                  ("capped Ward noisy + min share 0.10", {"noisy_o": dict(W), "noisy_th": 2.6, "noisy_share": 0.10}),
                  ("capped Ward noisy + neighbour blend 0.25", {"noisy_o": dict(W, nbr=0.25), "noisy_th": 2.6}),
                  ("capped Ward noisy + margin 0.1 centroids", {"noisy_o": dict(W, margin=0.1, final_cent=1), "noisy_th": 2.6}),
                  ("capped Ward noisy + Viterbi pen 0.15", {"noisy_o": dict(W, smooth="viterbi", pen=0.15), "noisy_th": 2.6}),
                  ("capped Ward noisy, no reassignment rounds", {"noisy_o": dict(W, rounds=1), "noisy_th": 2.6}),
                  ]
    g["tta"] = [("baseline (app)", {})]
    g["tta"].append(("shifted sub-windows ±0.25 s (3x cost), all", {"pc": P["tta0.25"]}))
    g["tta"].append(("shifted sub-windows ±0.25 s (3x cost), noisy", {"noisy_pc": P["tta0.25"]}))
    for a in (0.25, 0.5, 1.0):
        g["tta"].append((f"neighbour blend {a} (free), all", {"nbr": a}))
        g["tta"].append((f"neighbour blend {a} (free), noisy", {"noisy_o": {"nbr": a}}))
    return g


def fmt(r: E.Res) -> str:
    return f"{r.wrong:4.1f}/{r.der:4.1f}/{int(round(100*r.cnt)):3d}"


def run_group(name: str, variants: list, set_name: str, overlaps: bool = False, conds=None) -> list:
    import common
    ids = common.sets()[set_name]
    conds = conds or E.CONDS
    rows = []
    base = None
    print(f"== {name} ({set_name}, {len(ids)} recordings){' +overlap notes' if overlaps else ''}: "
          f"wrong name / DER / count±1 %", flush=True)
    print(f"{'variant':58s} " + " ".join(f"{c:>13s}" for c in conds) + "   noisy-avg  miss(b/h)  W/L babble+hall")
    for label, o in variants:
        t0 = time.perf_counter()
        res = {c: E.evaluate(ids, c, o, overlaps) for c in conds}
        if base is None:
            base = res
        nc = [c for c in conds if c != "clean"]
        avg = sum(res[c].wrong for c in nc) / max(1, len(nc))
        w = l = 0
        for c in ("babble5", "hall"):
            if c not in res:
                continue
            for sid in ids:
                a, b = res[c].per_file[sid], base[c].per_file[sid]
                d = a.pct(a.conf1) - b.pct(b.conf1)
                w += d < -2
                l += d > 2
        row = {"group": name, "set": set_name, "label": label, "overlaps": overlaps,
               "res": {c: {"wrong": round(res[c].wrong, 2), "der": round(res[c].der, 2), "cnt": res[c].cnt,
                           "miss": round(res[c].miss, 2), "fa": round(res[c].fa, 2), "noisy": res[c].noisy}
                       for c in conds},
               "noisy_avg": round(avg, 2), "wl": [int(w), int(l)], "secs": round(time.perf_counter() - t0, 1)}
        rows.append(row)
        mb = "/".join(f"{res[c].miss:4.1f}" for c in ("babble5", "hall") if c in res)
        print(f"{label[:58]:58s} " + " ".join(f"{fmt(res[c]):>13s}" for c in conds)
              + f"   {avg:5.1f}     {mb}   {w}/{l}", flush=True)
    out = E.CACHE / "results"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{set_name}_{name}{'_ov' if overlaps else ''}.json").write_text(json.dumps(rows, indent=1))
    return rows


def drops(ids, conds) -> None:
    """What does a higher NOISY_MIN_SHARE remove: crowd, a fragment of someone who is still there, or a person?"""
    import numpy as np
    import common
    for share in (0.05, 0.08, 0.10, 0.15):
        print(f"-- noisy min share {share}")
        for c in conds:
            tot = {"crowd": [0, 0.0], "fragment": [0, 0.0], "person": [0, 0.0]}
            lost_people = 0
            for sid in ids:
                f = E.feat(sid, c)
                if f.snr >= 14:
                    continue
                full, _ = E.diarize(f, {"noisy_share": 0.0})
                kept, _ = E.diarize(f, {"noisy_share": share})
                keptc = {t[2] for t in kept}
                ref = common.load_ref(sid)
                n = int(common.load_meta(sid)["duration"] * 100) + 2
                spk = sorted({r[2] for r in ref})
                R = np.zeros((n, len(spk)), bool)
                for s0, e0, l in ref:
                    R[int(s0 * 100):int(e0 * 100), spk.index(l)] = True
                hc = sorted({t[2] for t in full})
                H = np.zeros((n, len(hc)), bool)
                for s0, e0, l in full:
                    H[int(s0 * 100):int(e0 * 100), hc.index(l)] = True
                co = R.T.astype(float) @ H.astype(float)  # ref x hyp frames together
                for j, h in enumerate(hc):
                    if h in keptc:
                        continue
                    d = H[:, j].sum()
                    r = int(co[:, j].argmax())
                    if co[r, j] / max(d, 1) < 0.5:
                        kind = "crowd"
                    else:
                        others = [co[r, k] for k, hh in enumerate(hc) if hh in keptc]
                        kind = "fragment" if others and max(others) >= co[r, j] else "person"
                        lost_people += kind == "person"
                    tot[kind][0] += 1
                    tot[kind][1] += d / 100
            print(f"   {c:8s} " + "  ".join(f"{k}: {v[0]} voices, {v[1]:.0f} s" for k, v in tot.items()))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("arg", nargs="?")
    ap.add_argument("--set", default="dev")
    ap.add_argument("--cond", default=",".join(E.CONDS))
    ap.add_argument("--overlaps", action="store_true")
    a = ap.parse_args()
    import common
    ids = common.sets()[a.set]
    conds = a.cond.split(",")
    if a.cmd == "list":
        for k, v in groups().items():
            print(k, len(v))
    elif a.cmd == "pre":
        for tag in a.arg.split(","):
            pc = PCS[tag]
            t0 = time.perf_counter()
            dur = 0.0
            for c in conds:
                for sid in ids:
                    E.prints(sid, c, pc)
                    dur += common.load_meta(sid)["duration"]
            dt = time.perf_counter() - t0
            print(f"pre {tag} {a.set}: {dt:.0f} s for {dur:.0f} s of audio (rtf {dt/dur:.4f}, includes cache hits)",
                  flush=True)
    elif a.cmd == "check":
        run_group("check", [("baseline (app), no overlap notes", {})], a.set)
        run_group("check", [("baseline (app), with overlap notes", {})], a.set, overlaps=True)
        for c in conds:
            f = [E.feat(s, c) for s in ids]
            print(c, "SNR est: min %.1f median %.1f max %.1f; noisy(<14): %d/%d" % (
                min(x.snr for x in f), sorted(x.snr for x in f)[len(f) // 2], max(x.snr for x in f),
                sum(x.snr < 14 for x in f), len(f)))
    elif a.cmd == "drops":
        drops(ids, conds)
    elif a.cmd == "exp":
        g = groups()
        for name in a.arg.split(","):
            run_group(name, g[name], a.set, overlaps=a.overlaps, conds=conds)
    else:
        sys.exit("unknown command")


if __name__ == "__main__":
    main()
