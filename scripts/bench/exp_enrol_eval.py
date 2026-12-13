"""Registered-voice experiment: tables. Run exp_enrol_extract.py first.

  python exp_enrol_eval.py base            # reproduce enrol_eval.py + score distributions
  python exp_enrol_eval.py multi           # 1. multi-condition enrolment
  python exp_enrol_eval.py norm            # 2. score normalisation
  python exp_enrol_eval.py rules           # 3. margin / noise-aware rules (trade-off tables)
  python exp_enrol_eval.py prints          # 4. which prints to keep, wrong confirmations
  python exp_enrol_eval.py length          # 5. registration length
  python exp_enrol_eval.py final --set test   # the chosen policy next to the current one
"""
from __future__ import annotations

import argparse
import itertools

import numpy as np

import exp_enrol_lib as L
from exp_enrol_lib import Rule, enrol, evaluate, fmt

PAIRS = [("clean", "clean"), ("clean", "noise10"), ("clean", "noise5"), ("clean", "noise0"), ("clean", "babble5"),
         ("clean", "hall"), ("hall", "hall"), ("hall", "clean")]
APP = Rule(name="app today")


def row(data, rule, policy, pairs=PAIRS, gallery="rec", **kw):
    return [evaluate(data, tc, rule, policy, ec, gallery, **kw) for ec, tc in pairs]


def table(data, rows, pairs=PAIRS, gallery="rec"):
    """rows: (label, rule, policy). Cell: right auto-names % / WRONG auto-names / right suggestions % + wrong."""
    print("| policy | " + " | ".join(f"{e}→{t}" for e, t in pairs) + " |")
    print("|---|" + "---|" * len(pairs))
    for label, rule, policy in rows:
        print(f"| {label} | " + " | ".join(fmt(t) for t in row(data, rule, policy, pairs, gallery)) + " |")


def strangers(data, rule, policy, conds=L.CONDS, enrol_cond="clean"):
    """Wrong names when nobody in the room is registered (auto / suggested), summed over conditions."""
    a = m = f = 0
    for c in conds:
        t = evaluate(data, c, rule, policy, enrol_cond, "strangers")
        a += t["auto_wrong"]
        m += t["maybe_wrong"]
        f += t["found"]
    return a, m, f


def scores(data, policy="single", enrol_cond="clean", rule=APP):
    """Genuine score and best impostor score (all-gallery) for every found speaker whose true person is enrolled."""
    out = {}
    reg = {}
    for sid, d in data.items():
        for who, p in d["people"].items():
            pr = enrol(p, policy, enrol_cond)
            if pr:
                reg[(sid, who)] = pr
    allkeys = list(reg)
    for c in L.CONDS:
        gen, imp, imp_all = [], [], []
        for sid, d in data.items():
            t = d["test"][c]
            ks = sorted(t["spk"])
            if not ks:
                continue
            keys = [k for k in allkeys if not L.sibling(k[0], sid)]
            S = L.score_matrix(np.stack([t["spk"][k]["cent"] for k in ks]), [reg[k] for k in keys], rule)
            for i, k in enumerate(ks):
                tk = (sid, t["spk"][k]["truth"])
                others = [S[i, j] for j, kk in enumerate(keys) if kk != tk]
                if tk in reg:
                    gen.append(S[i, keys.index(tk)])
                    imp.append(max(others))
                imp_all.append(max(others))
        out[c] = (np.array(gen), np.array(imp), np.array(imp_all))
    return out


def show_scores(data, policy, enrol_cond="clean", rule=APP):
    print(f"\nscores, enrol={enrol_cond}, policy={policy}, norm={rule.norm or 'raw'} "
          f"(genuine: 10th/50th/90th pct | best impostor in an everyone-registered gallery: 50th/90th/max)")
    for c, (g, i, ia) in scores(data, policy, enrol_cond, rule).items():
        print(f"  {c:8s} n={len(g):3d} genuine {np.percentile(g, 10):.2f}/{np.median(g):.2f}/{np.percentile(g, 90):.2f}"
              f" | impostor {np.median(ia):.2f}/{np.percentile(ia, 90):.2f}/{ia.max():.2f}"
              f" | genuine above every impostor max: {100 * np.mean(g > ia.max()):.0f}%")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what")
    ap.add_argument("--set", default="dev")
    a = ap.parse_args()
    data = L.load(a.set)
    n_people = sum(len(d["people"]) for d in data.values())
    print(f"set={a.set} recordings={len(data)} people enrolled={n_people}")
    globals()["do_" + a.what](data)


def do_base(data):
    table(data, [("app today (single print, 0.75/0.65)", APP, "single")])
    for g in ("all",):
        print(f"\ngallery={g}")
        table(data, [("app today", APP, "single")], gallery=g)
    print("\nstrangers (auto wrong, suggested wrong, found speakers):", strangers(data, APP, "single"))
    show_scores(data, "single")
    show_scores(data, "single", "hall")


NOISY_T = ["noise10", "noise5", "noise0", "babble5", "hall"]


def do_multi(data):
    pols = ["single", "multi:asset", "multi:assetx", "multi:noise", "multi:free", "avg:asset", "avg:assetx", "avg:noise",
            "avg:free", "multi:rev", "multi:rev+rev2", "multi:revbab", "multi:revbabx", "multi:bab5", "multi:bab5x",
            "multi:dem5", "multi:dem10", "multi:pink5", "multi:revpink"]
    pairs = [("clean", c) for c in L.CONDS]
    for g in ("rec", "all"):
        print(f"\n### gallery={g}, rule = app today (0.75 / 0.65). Cell: right auto / WRONG auto / right suggested + wrong suggested")
        table(data, [(p, APP, p) for p in pols], pairs=pairs, gallery=g)
    print("\nstrangers, all 6 conditions (wrong auto, wrong suggested, found speakers):")
    for p in pols:
        print(f"  {p:14s}", strangers(data, APP, p))
    for p in ("multi:assetx", "multi:free", "avg:assetx"):
        show_scores(data, p)


def sweep_zero_wrong(data, policy, base: Rule, grid, enrol_cond="clean"):
    """Lowest auto threshold with no wrong auto-name at it or above it, over rec + all galleries (6 conditions)
    and the strangers test. Returns (threshold, worst wrong score seen)."""
    preps = [L.prepare(data, c, base, policy, enrol_cond, g) for c in L.CONDS for g in ("rec", "all", "strangers")]
    best = None
    for th in sorted(grid, reverse=True):
        r = Rule(**{**base.__dict__, "auto": th, "maybe": min(base.maybe, th)})
        if sum(L.tally(p, r)["auto_wrong"] for p in preps) > 0:
            break
        best = th
    return best


def at(base: Rule, **kw) -> Rule:
    return Rule(**{**base.__dict__, **kw})


def do_norm(data):
    coh = {k: L.load_cohort(k) for k in ("clean", "revbab", "dem5")}
    coh["mixed"] = np.concatenate([coh["clean"], coh["revbab"], coh["dem5"]])
    print("cohort voices:", len(coh["clean"]))
    rows = []
    raw_grid = np.round(np.arange(0.40, 0.90, 0.01), 2)
    cfgs = [("raw cosine", Rule(), raw_grid)]
    for norm, ck, k in itertools.product("szt", ("clean", "mixed"), (10, 30)):
        cfgs.append((f"{norm}-norm, cohort {ck}, top {k}", Rule(norm=norm, cohort=coh[ck], topk=k),
                     np.round(np.arange(1.0, 12.0, 0.1), 1)))
    for policy in ("single", "multi:assetx", "multi:noise"):
        print(f"\n### enrolment = {policy}. Auto threshold = lowest with zero wrong auto-names on dev (rec + everyone "
              f"registered + strangers, 6 conditions), then the same with a safety step (+0.05 cosine, or +10% for "
              f"normalised scores). Cell: right auto-names % (rec gallery).")
        print("| scoring | zero-wrong threshold | " + " | ".join(f"clean→{c}" for c in L.CONDS) + " | with safety step: " +
              " | ".join(L.CONDS) + " |")
        print("|---|---|" + "---|" * 13)
        for label, base, grid in cfgs:
            base = at(base, maybe=-99.0)
            th = sweep_zero_wrong(data, policy, base, grid)
            if th is None:
                print(f"| {label} | none in grid |")
                continue
            cells = []
            for t2 in (th, th + 0.05 if not base.norm else th * 1.1):
                for c in L.CONDS:
                    t = evaluate(data, c, at(base, auto=t2, maybe=t2), policy)
                    cells.append(f"{100 * t['auto_ok'] / max(t['enrolled'], 1):.0f}%")
            print(f"| {label} | {th:.2f} | " + " | ".join(cells[:6]) + " |  | " + " | ".join(cells[6:]) + " |")


def summarise(data, rule, policy, enrol_cond="clean"):
    """(right auto on clean, right auto summed over 5 noisy conditions, wrong auto rec, wrong auto all-gallery,
    wrong auto strangers, right suggestions noisy, wrong suggestions rec)"""
    r = {c: evaluate(data, c, rule, policy, enrol_cond, "rec") for c in L.CONDS}
    al = {c: evaluate(data, c, rule, policy, enrol_cond, "all") for c in L.CONDS}
    st = strangers(data, rule, policy, enrol_cond=enrol_cond)
    return {"clean_ok": r["clean"]["auto_ok"], "noisy_ok": sum(r[c]["auto_ok"] for c in NOISY_T),
            "hall_ok": r["hall"]["auto_ok"],
            "wrong_rec": sum(v["auto_wrong"] for v in r.values()), "wrong_all": sum(v["auto_wrong"] for v in al.values()),
            "wrong_str": st[0], "sug_ok": sum(r[c]["maybe_ok"] for c in NOISY_T),
            "sug_wrong": sum(v["maybe_wrong"] for v in r.values()), "sug_str": st[1],
            "n": r["clean"]["enrolled"], "all_ok": sum(al[c]["auto_ok"] for c in NOISY_T)}


def do_rules(data):
    coh = L.load_cohort("clean")
    n = evaluate(data, "clean", APP)["enrolled"]
    print(f"enrolled people per condition: {n}; 'noisy' = 5 noisy conditions pooled ({5 * n} chances)")
    hdr = ("| enrolment | rule | clean right | noisy right (of %d) | hall right | WRONG auto: rec / everyone / strangers | "
           "noisy suggestions right | wrong suggestions rec / strangers |" % (5 * n))
    for policy in ("single", "multi:assetx", "multi:noise", "multi:free", "avg:assetx"):
        print(f"\n### {policy}: plain thresholds\n{hdr}\n|---|---|---|---|---|---|---|---|")
        for auto, maybe in [(0.75, 0.65), (0.75, 0.60), (0.75, 0.55), (0.72, 0.60), (0.70, 0.60), (0.68, 0.55),
                            (0.65, 0.55), (0.60, 0.50), (0.55, 0.50)]:
            s = summarise(data, Rule(auto=auto, maybe=maybe), policy)
            print(f"| {policy} | auto {auto} / maybe {maybe} | {s['clean_ok']} | {s['noisy_ok']} | {s['hall_ok']} | "
                  f"{s['wrong_rec']} / {s['wrong_all']} / {s['wrong_str']} | {s['sug_ok']} | {s['sug_wrong']} / {s['sug_str']} |")
        print(f"\n### {policy}: floor + margin rules (auto 0.75 kept; below it, auto-name if score >= floor and it beats "
              f"every rival by the margin). Only rules with zero wrong auto-names in all three galleries are listed, "
              f"best 12 by noisy right.\n{hdr}\n|---|---|---|---|---|---|---|---|")
        res = []
        for floor, margin, noisy_only, cm in itertools.product(
                (0.45, 0.50, 0.55, 0.60, 0.65, 0.70), (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30), (False, True),
                (False, True)):
            rule = Rule(floor=floor, margin=margin, noisy_only=noisy_only, cohort_margin=cm, cohort=coh,
                        maybe=min(0.65, floor))
            s = summarise(data, rule, policy)
            res.append((s, floor, margin, noisy_only, cm))
        ok = [r for r in res if r[0]["wrong_rec"] + r[0]["wrong_all"] + r[0]["wrong_str"] == 0]
        ok.sort(key=lambda r: (-r[0]["noisy_ok"], -r[1], -r[2]))
        for s, floor, margin, no, cm in ok[:12]:
            print(f"| {policy} | floor {floor} margin {margin}{' noisy-only' if no else ''}{' +cohort rivals' if cm else ''} | "
                  f"{s['clean_ok']} | {s['noisy_ok']} | {s['hall_ok']} | 0 / 0 / 0 | {s['sug_ok']} | {s['sug_wrong']} / {s['sug_str']} |")
        print(f"\n{policy}: wrong auto-names (rec+everyone+strangers) by floor (rows) x margin (cols), "
              f"cohort rivals on, all rooms; in brackets noisy right")
        print("floor\\margin " + " ".join(f"{m:>9.2f}" for m in (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30)))
        for floor in (0.45, 0.50, 0.55, 0.60, 0.65, 0.70):
            cells = []
            for margin in (0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30):
                s = next(r[0] for r in res if r[1] == floor and r[2] == margin and not r[3] and r[4])
                cells.append(f"{s['wrong_rec'] + s['wrong_all'] + s['wrong_str']:3d} ({s['noisy_ok']:3d})")
            print(f"{floor:<12.2f} " + " ".join(cells))


def do_buffer(data):
    """Fair comparison: every enrolment policy / rule at the same distance above the highest threshold at which it
    still made a wrong auto-name on dev (rec + everyone-registered + strangers galleries, 6 conditions)."""
    coh = L.load_cohort("clean")
    grid = np.round(np.arange(0.50, 0.90, 0.005), 3)
    n = evaluate(data, "clean", APP)["enrolled"]
    print(f"Cell: right auto-names clean (of {n}) / 5 noisy conditions (of {5 * n}) / hall (of {n}); "
          f"[wrong suggestions: rec gallery + strangers], suggestions offered from 0.10 below the auto threshold")
    print("| enrolment | margin rule | highest threshold with a wrong auto-name | at +0.03 | at +0.05 | at +0.08 | at 0.75 (today's threshold) |")
    print("|---|---|---|---|---|---|---|")
    pols = ["single", "multi:free", "multi:noise", "multi:assetx", "avg:free", "avg:noise", "avg:assetx", "multi:rev"]
    for policy in pols:
        for margin, cm in ((0.0, False), (0.05, True), (0.10, True), (0.10, False)):
            def rule_at(th):
                # one threshold th: auto-name if score >= th and (no margin rule or margin passed)
                return Rule(auto=9.0, floor=th, margin=margin, cohort_margin=cm, cohort=coh, maybe=th - 0.10) if margin \
                    else Rule(auto=th, maybe=th - 0.10)
            preps = [L.prepare(data, c, rule_at(0.7), policy, "clean", g) for c in L.CONDS for g in ("rec", "all", "strangers")]
            tw = max([th for th in grid if sum(L.tally(p, rule_at(th))["auto_wrong"] for p in preps) > 0], default=None)
            cells = []
            for th in ([tw + 0.03, tw + 0.05, tw + 0.08] if tw else []) + [0.75]:
                sm = summarise(data, rule_at(th), policy)
                assert th == 0.75 or sm["wrong_rec"] + sm["wrong_all"] + sm["wrong_str"] == 0
                cells.append(f"{th:.3f}: {sm['clean_ok']} / {sm['noisy_ok']} / {sm['hall_ok']} [{sm['sug_wrong']}+{sm['sug_str']}]"
                             + (f" WRONG {sm['wrong_rec']}+{sm['wrong_all']}+{sm['wrong_str']}" if sm["wrong_rec"] + sm["wrong_all"] + sm["wrong_str"] else ""))
            lab = "none" if not margin else f"beat every rival by {margin}" + (" (cohort voices count as rivals)" if cm else "")
            print(f"| {policy} | {lab} | {tw} | " + " | ".join(cells) + " |")


def new_rule(coh, floor=0.69, margin=0.05):
    """The proposed matching rule: today's thresholds, plus a second route to an automatic name."""
    return Rule(auto=0.75, maybe=0.65, floor=floor, margin=margin, cohort_margin=True, cohort=coh)


def do_stability(data):
    """How sensitive is the proposed rule to its two numbers and to which cohort voices are used? (dev)"""
    coh = L.load_cohort("clean")
    rng = np.random.default_rng(0)
    perm = rng.permutation(len(coh))
    print("| enrolment | floor | margin | cohort | clean right | noisy right | hall right | WRONG auto rec / everyone / strangers |")
    print("|---|---|---|---|---|---|---|---|")
    for policy in ("multi:free", "single"):
        for floor, margin in itertools.product((0.65, 0.67, 0.69, 0.71, 0.73), (0.03, 0.05, 0.08)):
            sm = summarise(data, new_rule(coh, floor, margin), policy)
            print(f"| {policy} | {floor} | {margin} | all 232 | {sm['clean_ok']} | {sm['noisy_ok']} | {sm['hall_ok']} | "
                  f"{sm['wrong_rec']} / {sm['wrong_all']} / {sm['wrong_str']} |")
        for name, idx in (("random half A (116)", perm[:116]), ("random half B (116)", perm[116:]),
                          ("random 58", perm[:58]), ("random 29", perm[:29])):
            sub = coh[idx]
            sm = summarise(data, new_rule(sub), policy)
            print(f"| {policy} | 0.69 | 0.05 | {name} | {sm['clean_ok']} | {sm['noisy_ok']} | {sm['hall_ok']} | "
                  f"{sm['wrong_rec']} / {sm['wrong_all']} / {sm['wrong_str']} |")


def do_final(data):
    """The shipped candidate next to the app today. B = for a registration made in a quiet room (app room estimate
    >= 14 dB): 3 synthetic noisy copies stored as extra prints + a second route to an automatic name. A noisy
    registration is handled exactly as today."""
    coh = L.load_cohort("clean")
    new = at(new_rule(coh), route_min_snr=14.0)
    rows = [("app today: one print, 0.75 / 0.65", APP, "single"),
            ("A: quiet registration also stores 3 synthetic noisy copies; thresholds as today", APP, "gated:free@14"),
            ("B: A + second route (score >= 0.69, 0.05 clear of every rival incl. 232 cohort voices; quiet registrations only)", new, "gated:free@14"),
            ("(second route only, one print)", new, "single")]
    n_quiet = sum(L.reg_snr(sid, w, "clean") >= 14 for sid, d in data.items() for w in d["people"])
    print(f"registrations counted as quiet (>= 14 dB) on clean audio: {n_quiet} of {sum(len(d['people']) for d in data.values())}")
    for ec in ("clean", "hall", "noise5", "babble5"):
        pairs = [(ec, c) for c in L.CONDS]
        print(f"\n### registered in: {ec}. Gallery = people of the recording. Cell: right auto / WRONG auto / right suggested + wrong suggested")
        table(data, rows, pairs=pairs, gallery="rec")
        print(f"\nregistered in: {ec}. WRONG auto-names (and wrong suggestions) summed over the 6 test conditions: "
              f"everyone-registered gallery | strangers (of {sum(evaluate(data, c, APP, gallery='strangers')['found'] for c in L.CONDS)} found speakers)")
        for label, rule, policy in rows:
            al = [evaluate(data, c, rule, policy, ec, "all") for c in L.CONDS]
            st = [evaluate(data, c, rule, policy, ec, "strangers") for c in L.CONDS]
            print(f"- {label}: {sum(t['auto_wrong'] for t in al)} ({sum(t['maybe_wrong'] for t in al)}) | "
                  f"{sum(t['auto_wrong'] for t in st)} ({sum(t['maybe_wrong'] for t in st)})")
    print("\n### counts, registered clean")
    for label, rule, policy in rows:
        sm = summarise(data, rule, policy)
        print(f"- {label}: clean {sm['clean_ok']}/{sm['n']}, 5 noisy conditions {sm['noisy_ok']}/{5 * sm['n']}, hall {sm['hall_ok']}/{sm['n']}, "
              f"wrong auto rec/everyone/strangers {sm['wrong_rec']}/{sm['wrong_all']}/{sm['wrong_str']}")


# ---------------- 4. which prints to keep ----------------
def do_prints(data):
    later = ["noise10", "noise5", "babble5", "hall", "noise0"]   # confirmed prints from later, noisy recordings

    def reg(p):
        return L.mean_print(p["cond"]["clean"])

    def noisy(p):
        return [L.mean_print(p["cond"][c]) for c in later if p["cond"][c] is not None]

    pols = {
        "registration print only": lambda s, w, p: [reg(p)],
        "newest 5 (app today): registration print pushed out": lambda s, w, p: ([reg(p)] + noisy(p))[-5:],
        "registration + newest 4": lambda s, w, p: [reg(p)] + noisy(p)[-4:],
        "registration + newest 2": lambda s, w, p: [reg(p)] + noisy(p)[-2:],
        "registration + all 5 noisy": lambda s, w, p: [reg(p)] + noisy(p),
    }
    pairs = [("clean", c) for c in L.CONDS]
    print("### A. A person whose 5 later confirmed prints all come from noisy rooms (same speech as the registration "
          "clip, in noise10/noise5/babble5/hall/noise0). Rule: app today. Cell: right auto / WRONG auto / right suggested + wrong")
    for g in ("rec", "all"):
        print(f"\ngallery={g}")
        print("| stored prints | " + " | ".join(f"→{t}" for _, t in pairs) + " | strangers wrong auto / suggested |")
        print("|---|" + "---|" * (len(pairs) + 1))
        rows = [(lab, fn, APP) for lab, fn in pols.items()]
        rows += [(f"registration + newest 4, auto-name only if cosine to registration print >= {a}",
                  pols["registration + newest 4"], at(APP, anchor=a)) for a in (0.4, 0.5, 0.6)]
        for label, fn, rule in rows:
            cells = [fmt(evaluate(data, tc, rule, gallery=g, prints_fn=fn)) for _, tc in pairs]
            st = [evaluate(data, tc, rule, gallery="strangers", prints_fn=fn) for _, tc in pairs]
            print(f"| {label} | " + " | ".join(cells) + f" | {sum(t['auto_wrong'] for t in st)} / {sum(t['maybe_wrong'] for t in st)} |")

    # B. one wrong confirmation: person P holds one print that is really Q's voice (Q = another speaker of the
    # same recording). One trial per ordered pair (P, Q).
    print("\n### B. One wrong confirmation: P's record holds one print made from Q's voice (Q's clean first-half print; "
          "Q is in the same recording). One trial per (P, Q) pair, clean test audio and hall test audio.")
    print("| case | stored prints for P | trials | Q's lines auto-named P (WRONG) | Q's lines suggested 'P?' | P still auto-named right | Q auto-named right |")
    print("|---|---|---|---|---|---|---|")
    gates = [None, 0.3, 0.4, 0.5, 0.6]
    for tc in ("clean", "hall"):
        for q_registered in (True, False):
            for label, build in [
                ("reg + wrong", lambda rp, wp, nz: [rp, wp]),
                ("newest 5, reg pushed out: 4 noisy + wrong", lambda rp, wp, nz: (nz + [wp])[-5:]),
                ("reg + 3 noisy + wrong", lambda rp, wp, nz: [rp] + nz[-3:] + [wp]),
            ] + [(f"reg + wrong, gate: keep a new print only if cosine to registration print >= {g}",
                  (lambda g: lambda rp, wp, nz: [rp] + ([wp] if float(rp @ wp) >= g else []))(g)) for g in gates[1:]
            ] + [(f"reg + wrong, anchor: auto-name only if cosine to registration print >= {a}",
                  lambda rp, wp, nz: [rp, wp]) for a in (0.4, 0.5, 0.6)]:
                rule = at(APP, anchor=float(label.split(">= ")[1])) if "anchor" in label else APP
                trials = wrong = sug = p_ok = q_ok = 0
                for sid, d in data.items():
                    t = d["test"][tc]
                    ks = sorted(t["spk"])
                    if not ks:
                        continue
                    cents = np.stack([t["spk"][k]["cent"] for k in ks])
                    truth = [t["spk"][k]["truth"] for k in ks]
                    names = list(d["people"])
                    for P, Q in itertools.permutations(names, 2):
                        if P not in d["present"] or Q not in d["present"] or Q not in truth:
                            continue
                        trials += 1
                        gal, prs = [], []
                        for w in names:
                            if w == Q and not q_registered:
                                continue
                            p = d["people"][w]
                            prs.append(build(reg(p), reg(d["people"][Q]), noisy(p)) if w == P else [reg(p)])
                            gal.append(w)
                        res = L.decide(L.score_matrix(cents, prs, APP), rule, noisy=False,
                                       S0=cents @ np.stack([x[0] for x in prs]).T)
                        for i, (j, status, _) in enumerate(res):
                            if j is None:
                                continue
                            if truth[i] == Q and gal[j] == P:
                                wrong += status == "known"
                                sug += status == "maybe"
                            if truth[i] == gal[j] == P and status == "known":
                                p_ok += 1
                            if truth[i] == gal[j] == Q and status == "known":
                                q_ok += 1
                print(f"| →{tc}, Q {'registered' if q_registered else 'NOT registered'} | {label} | {trials} | {wrong} | {sug} | {p_ok} | {q_ok if q_registered else '-'} |")

    # C. what would a quality gate throw away?
    print("\n### C. Cosine of a candidate print to the person's registration print (clean)")
    own = {c: [] for c in later}
    cent_own = {c: [] for c in L.CONDS}
    other = []
    for sid, d in data.items():
        for w, p in d["people"].items():
            for c in later:
                if p["cond"][c] is not None:
                    own[c].append(float(reg(p) @ L.mean_print(p["cond"][c])))
            for w2, p2 in d["people"].items():
                if w2 != w:
                    other.append(float(reg(p) @ reg(p2)))
            for c in L.CONDS:   # the print a confirmation would really add: the found speaker's centroid
                for k, v in d["test"][c]["spk"].items():
                    if v["truth"] == w:
                        cent_own[c].append(float(reg(p) @ v["cent"]))
    q = lambda a: f"n={len(a)} min {min(a):.2f} / 10th {np.percentile(a, 10):.2f} / median {np.median(a):.2f}"
    for c in later:
        print(f"  own voice, same speech in {c:8s}: {q(own[c])}")
    for c in L.CONDS:
        print(f"  own voice, found speaker's centroid in a {c:8s} recording: {q(cent_own[c])}"
              f"  | share >= 0.4: {100 * np.mean(np.array(cent_own[c]) >= 0.4):.0f}%  >= 0.5: {100 * np.mean(np.array(cent_own[c]) >= 0.5):.0f}%"
              f"  >= 0.6: {100 * np.mean(np.array(cent_own[c]) >= 0.6):.0f}%")
    o = np.array(other)
    print(f"  another person of the same recording (clean): n={len(o)} median {np.median(o):.2f} / 90th {np.percentile(o, 90):.2f} / max {o.max():.2f}"
          f"  | share >= 0.4: {100 * np.mean(o >= 0.4):.0f}%  >= 0.5: {100 * np.mean(o >= 0.5):.0f}%  >= 0.6: {100 * np.mean(o >= 0.6):.0f}%")


# ---------------- 5. registration length ----------------
def do_length(data):
    for need in (20, 0):
        print(f"\n### people with >= {need or 'N'} s of non-overlapped speech in the first half"
              f"{' (the same people in every row)' if need else ' (more people for short clips)'}. Rule: app today.")
        print("| registration speech | people | clean→clean | clean→hall | hall→hall | hall→clean |")
        print("|---|---|---|---|---|---|")
        for nsec in (5, 10, 15, 20):
            cells = []
            for ec, tc in (("clean", "clean"), ("clean", "hall"), ("hall", "hall"), ("hall", "clean")):
                fn = lambda s, w, p: (None if p["avail"] < (need or nsec) or p["len"].get((ec, nsec)) is None
                                      else [L.mean_print(p["len"][(ec, nsec)])])
                keep = {(s, w) for s, d in data.items() for w, p in d["people"].items() if fn(s, w, p)}
                t = evaluate(data, tc, APP, prints_fn=fn)
                # count only the people who were enrolled in this row
                t["enrolled"] = sum(1 for s, w in keep if w in data[s]["present"])
                cells.append(fmt(t))
            print(f"| {nsec} s | {t['enrolled']} | " + " | ".join(cells) + " |")




if __name__ == "__main__":
    main()
