"""Registered-voice experiment, step 2: enrolment + matching policies evaluated offline on the cached prints
from exp_enrol_extract.py. Used by exp_enrol_eval.py.

Counting is the same as enrol_eval.py: per recording, people enrolled from the first half are matched against
the speakers found in the second half; `enrolled` = enrolled people who do speak in the second half.
Three galleries:
  rec        only the people of that recording are registered (enrol_eval.py's protocol)
  all        everyone enrolled in the whole set is registered (a bigger address book: more chances to be wrong)
  strangers  only people from OTHER recordings are registered, so every name given is wrong
"""
from __future__ import annotations

import pickle
from dataclasses import dataclass, field

import numpy as np

import common

CACHE = common.DATA / "cache" / "exp_enrol"
CONDS = ["clean", "noise10", "noise5", "noise0", "babble5", "hall"]
AUG_ASSET = ["dem10", "dem5", "bab5", "rev", "revbab"]      # need bundled noise clips
AUG_ASSETX = ["dem10", "dem5", "bab5x", "rev", "revbabx"]  # babble from voices that are not in the test noise
AUG_FREE = ["rev", "pink5", "revpink"]                      # need nothing but numpy
# Long near-field meetings of one series: speaker labels are per recording, and telugu_009 SPEAKER_07 scores 0.85
# against telugu_021 SPEAKER_04 on clean audio (every other cross-recording pair is <= 0.63), so they are very
# likely the same person. People of a sibling recording are left out of the "all" and "strangers" galleries.
SIBLINGS = [{"telugu_009", "telugu_021"}, {"hindi_015", "hindi_023"}]


def sibling(a: str, b: str) -> bool:
    return a != b and any(a in g and b in g for g in SIBLINGS)


def unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 0 else v


def mean_print(w):
    return unit(w.mean(axis=0))


def load(set_name: str) -> dict:
    return {sid: pickle.load(open(CACHE / f"{sid}.pkl", "rb")) for sid in common.sets()[set_name]}


def load_cohort(kind: str = "clean") -> np.ndarray:
    c = pickle.load(open(CACHE / "cohort.pkl", "rb"))
    return np.stack([v[kind] for v in c.values()])


# ---------------- enrolment policies: person record -> list of stored prints ----------------
_snr: dict = {}


def reg_snr(sid: str, who: str, cond: str) -> float:
    """App room estimate (dB) of this person's registration-like clip (exp_enrol_snr.py); 99 (no speech) -> 0."""
    if not _snr:
        _snr.update(pickle.load(open(CACHE / "snr.pkl", "rb")))
    v = _snr[(sid, who)][cond]
    return 0.0 if v > 90 else v


def enrol(p: dict, policy: str = "single", cond: str = "clean", snr: float = 99.0) -> list[np.ndarray] | None:
    """single = the app today. multi:<set> = registration print + one print per augmented copy.
    avg:<set> = one print averaged over the clean and augmented copies. len:<n> = n seconds of speech."""
    kind, _, arg = policy.partition(":")
    if kind == "gated":   # gated:<set>@<dB>: noisy copies only for a quiet, clean-condition registration
        arg, _, cut = arg.partition("@")
        kind = "multi" if cond == "clean" and snr >= float(cut) else "single"
    if kind == "len":
        w = p["len"].get((cond, int(arg)))
        return None if w is None else [mean_print(w)]
    w = p["cond"].get(cond)
    if w is None:
        return None
    base = mean_print(w)
    if kind == "single":
        return [base]
    augs = {"asset": AUG_ASSET, "free": AUG_FREE, "assetx": AUG_ASSETX,
            "noise": ["dem10", "dem5", "rev"]}.get(arg) or arg.split("+")
    extra = [mean_print(p["aug"][a]) for a in augs]   # augmented copies are always made from the clean clip
    if kind == "multi":
        return [base] + extra
    if kind == "avg":
        return [unit(np.mean([base] + extra, axis=0))]
    raise ValueError(policy)


# ---------------- matching rules ----------------
@dataclass
class Rule:
    auto: float = 0.75          # score >= auto: named automatically
    maybe: float = 0.65         # score >= maybe: "Priya?"
    floor: float | None = None  # lower auto threshold, used only when the margin test passes
    margin: float = 0.0         # best person must beat the runner-up (other people, other speakers, cohort) by this
    noisy_only: bool = False    # the floor/margin route is open only when the room SNR < snr_cut
    snr_cut: float = 14.0
    norm: str = ""              # "" raw cosine | "s" adaptive s-norm | "z" z-norm (speaker side) | "t" (person side)
    topk: int = 20
    cohort: np.ndarray | None = None
    cohort_margin: bool = False  # cohort voices also count as runner-ups for the margin
    route_min_snr: float = 0.0   # the floor/margin route is only open for people whose registration clip was this quiet
    anchor: float = 0.0          # auto-name only if the cosine to the person's FIRST (registration) print >= anchor
    name: str = ""


def _norm_stats(V: np.ndarray, cohort: np.ndarray, topk: int):
    s = np.sort(V @ cohort.T, axis=1)[:, -topk:]
    return s.mean(axis=1), s.std(axis=1) + 1e-6


def score_matrix(cents: np.ndarray, people: list[list[np.ndarray]], rule: Rule) -> np.ndarray:
    """S[speaker, person] = best cosine over the person's prints (optionally normalised per print)."""
    S = np.zeros((len(cents), len(people)), dtype=np.float32)
    if rule.norm:
        mu_t, sd_t = _norm_stats(cents, rule.cohort, rule.topk)
    for j, prints in enumerate(people):
        P = np.stack(prints)
        raw = cents @ P.T
        if rule.norm:
            mu_e, sd_e = _norm_stats(P, rule.cohort, rule.topk)
            zt = (raw - mu_t[:, None]) / sd_t[:, None]
            ze = (raw - mu_e[None, :]) / sd_e[None, :]
            raw = {"s": 0.5 * (zt + ze), "z": zt, "t": ze}[rule.norm]
        S[:, j] = raw.max(axis=1)
    return S


def decide(S: np.ndarray, rule: Rule, noisy: bool, coh_best: np.ndarray | None = None,
           S0: np.ndarray | None = None, route: np.ndarray | None = None) -> list[tuple[int | None, str, float]]:
    """Greedy one-person-per-speaker assignment, as app.voice.match_speakers. Returns (person, status, score)."""
    n, m = S.shape
    low = rule.maybe if rule.floor is None else min(rule.maybe, rule.floor)
    order = sorted(((S[i, j], i, j) for i in range(n) for j in range(m)), reverse=True)
    out: list = [(None, "unknown", 0.0)] * n
    used_i, used_j = set(), set()
    for s, i, j in order:
        if i in used_i or j in used_j or s < low:
            continue
        status = "maybe" if s >= rule.maybe else "unknown"
        if s >= rule.auto:
            status = "known"
        elif rule.floor is not None and s >= rule.floor and (noisy or not rule.noisy_only) \
                and (route is None or route[j]):
            rivals = [S[i, k] for k in range(m) if k != j] + [S[k, j] for k in range(n) if k != i]
            if rule.cohort_margin and coh_best is not None:
                rivals.append(coh_best[i])
            if s - (max(rivals) if rivals else -1.0) >= rule.margin:
                status = "known"
        if status == "known" and rule.anchor and S0 is not None and S0[i, j] < rule.anchor:
            status = "maybe"
        if status != "unknown":
            out[i] = (j, status, float(s))
            used_i.add(i)
            used_j.add(j)
    return out


# ---------------- evaluation ----------------
_memo: dict = {}


def prepare(data: dict, test_cond: str, rule: Rule, policy="single", enrol_cond: str = "clean",
            gallery: str = "rec", prints_fn=None, drop=None) -> list:
    """Score matrices per recording (the slow part), reusable across decision rules.
    prints_fn(sid, who, person) overrides the enrolment policy (print-selection simulations).
    drop(sid) -> set of people left unregistered in that recording."""
    key = (id(data), test_cond, policy, enrol_cond, gallery, rule.norm, rule.topk, id(rule.cohort),
           rule.cohort_margin)
    key = key + (rule.route_min_snr,)
    if enrol_cond != "clean" and policy.split(":")[0] in ("multi", "avg"):
        raise ValueError("augmented copies were only made from clean registration clips")
    if prints_fn is None and drop is None and key in _memo:
        return _memo[key]
    reg: dict = {}
    for sid, d in data.items():
        for who, p in d["people"].items():
            if drop and who in drop(sid):
                continue
            pr = prints_fn(sid, who, p) if prints_fn else enrol(p, policy, enrol_cond, reg_snr(sid, who, enrol_cond))
            if pr:
                reg[(sid, who)] = pr
    out = []
    for sid, d in data.items():
        t = d["test"][test_cond]
        if not t["spk"]:
            continue
        own = [k for k in reg if k[0] == sid]
        keys = own if gallery == "rec" else [k for k in reg if not sibling(k[0], sid)
                                             and (gallery == "all" or k[0] != sid)]
        ks = sorted(t["spk"])
        item = {"found": len(ks), "S": None, "snr": t["snr"],
                "enrolled": 0 if gallery == "strangers" else sum(1 for _, w in own if w in d["present"])}
        if keys:
            cents = np.stack([t["spk"][k]["cent"] for k in ks])
            item["S"] = score_matrix(cents, [reg[k] for k in keys], rule)
            item["S0"] = cents @ np.stack([reg[k][0] for k in keys]).T
            item["route"] = np.array([reg_snr(k[0], k[1], enrol_cond) >= rule.route_min_snr for k in keys])
            item["ok"] = np.array([[keys[j] == (sid, t["spk"][k]["truth"]) for j in range(len(keys))] for k in ks])
            item["coh"] = (cents @ rule.cohort.T).max(axis=1) if rule.cohort_margin else None
        out.append(item)
    if prints_fn is None and drop is None:
        _memo[key] = out
    return out


def tally(prep: list, rule: Rule) -> dict:
    tot = {"enrolled": 0, "auto_ok": 0, "maybe_ok": 0, "auto_wrong": 0, "maybe_wrong": 0, "found": 0}
    for it in prep:
        tot["found"] += it["found"]
        tot["enrolled"] += it["enrolled"]
        if it["S"] is None:
            continue
        res = decide(it["S"], rule, noisy=it["snr"] < rule.snr_cut, coh_best=it["coh"], S0=it["S0"],
                     route=it["route"])
        for i, (j, status, _) in enumerate(res):
            if j is not None:
                tot[("auto_" if status == "known" else "maybe_") + ("ok" if it["ok"][i, j] else "wrong")] += 1
    return tot


def evaluate(data: dict, test_cond: str, rule: Rule, policy="single", enrol_cond: str = "clean",
             gallery: str = "rec", prints_fn=None, drop=None) -> dict:
    return tally(prepare(data, test_cond, rule, policy, enrol_cond, gallery, prints_fn, drop), rule)


def fmt(t: dict) -> str:
    n = max(t["enrolled"], 1)
    return f"{100 * t['auto_ok'] / n:3.0f}% / {t['auto_wrong']} / {100 * t['maybe_ok'] / n:3.0f}%+{t['maybe_wrong']}w"
