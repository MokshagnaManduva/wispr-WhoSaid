"""Experiment: can WhoSaid's speaker separation be made more robust to noise without a denoiser?

Library part: cached features (speech regions + window voiceprints for several window/VAD settings) and a
parameterised copy of backend/app/voice.py `diarize` / `_diarize_once`. With default options it reproduces the app
(checked against `--seg APP` by exp_cluster_run.py `check`). Nothing here changes the app or the harness.

Caches: $BENCH_DATA/cache/exp_cluster/.
"""
from __future__ import annotations

import os

os.environ.setdefault("VOICE_THREADS", "3")
os.environ.setdefault("OMP_NUM_THREADS", "3")

from dataclasses import dataclass, field  # noqa: E402

import numpy as np  # noqa: E402

import common  # noqa: E402
import systems  # noqa: E402
from app import config, voice  # noqa: E402
from score import Score, score  # noqa: E402

SR = 16000
CACHE = common.DATA / "cache" / "exp_cluster"
CONDS = ["clean", "noise10", "noise5", "noise0", "babble5", "hall"]
MIN_WIN = voice.MIN_WIN
MERGE_GAP = voice.MERGE_GAP
MAX_SEGMENT = voice.MAX_SEGMENT


# ----------------------------------------------------------------------------- features
@dataclass(frozen=True)
class PCfg:
    """How window voiceprints are made."""
    win: float = 1.5
    hop: float = 0.75
    vad_th: float = 0.5
    vad_min_speech: float = 0.25
    tta: float = 0.0  # > 0: average the prints of the window shifted by -tta, 0, +tta seconds

    @property
    def tag(self) -> str:
        return f"w{self.win}_h{self.hop}_v{self.vad_th}_ms{self.vad_min_speech}_t{self.tta}"

    @property
    def is_default(self) -> bool:
        return self == PCfg()


def speech_regions(x: np.ndarray, th: float = 0.5, min_speech: float = 0.25) -> list[tuple[float, float]]:
    import sherpa_onnx
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = str(config.MODELS_DIR / "silero_vad.onnx")
    cfg.silero_vad.threshold = th
    cfg.silero_vad.min_silence_duration = 0.3
    cfg.silero_vad.min_speech_duration = min_speech
    cfg.silero_vad.max_speech_duration = 30
    cfg.sample_rate = SR
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=60)
    win = cfg.silero_vad.window_size
    out: list[tuple[float, float]] = []

    def drain():
        while not vad.empty():
            seg = vad.front
            start = seg.start / SR
            out.append((start, start + len(seg.samples) / SR))
            vad.pop()

    for i in range(0, len(x), win):
        vad.accept_waveform(x[i:i + win])
        drain()
    vad.flush()
    drain()
    return out


def windows(regions, win: float, hop: float) -> list[tuple[float, float, int]]:
    wins = []
    for ri, (s, e) in enumerate(regions):
        length = e - s
        if length < MIN_WIN:
            continue
        if length <= win:
            wins.append((s, e, ri))
            continue
        t = s
        while t + win < e:
            wins.append((t, t + win, ri))
            t += hop
        wins.append((e - win, e, ri))
    return wins


def _embed_tta(x: np.ndarray, s: float, e: float, rs: float, re_: float, tta: float) -> np.ndarray:
    vs = [voice.embed(x[int(s * SR):int(e * SR)])]
    for d in (-tta, tta):
        a, b = s + d, e + d
        if a < rs - 1e-6 or b > re_ + 1e-6:  # stay inside the speech region
            continue
        vs.append(voice.embed(x[int(a * SR):int(b * SR)]))
    return voice.unit(np.mean(vs, axis=0))


def prints(sid: str, cond: str, pc: PCfg = PCfg()) -> voice.WindowPrints:
    if pc.is_default:
        return systems._prints(common.load_audio(sid, cond))  # the harness cache (same as --seg APP uses)
    path = CACHE / "prints" / pc.tag / cond / f"{sid}.npz"
    if path.exists():
        z = np.load(path)
        regions = [tuple(r) for r in z["regions"].tolist()]
        wins = [(float(a), float(b), int(c)) for a, b, c in z["wins"].tolist()]
        return voice.WindowPrints(regions, wins, z["X"])
    x = common.load_audio(sid, cond)
    if pc.vad_th == 0.5 and pc.vad_min_speech == 0.25:
        regions = prints(sid, cond).regions
    else:
        regions = speech_regions(x, pc.vad_th, pc.vad_min_speech)
    wins = windows(regions, pc.win, pc.hop)
    if not wins:
        X = np.zeros((0, 1), dtype=np.float32)
    elif pc.tta:
        X = np.stack([_embed_tta(x, a, b, regions[r][0], regions[r][1], pc.tta) for a, b, r in wins])
    else:
        X = np.stack([voice.embed(x[int(a * SR):int(b * SR)]) for a, b, _ in wins])
    wp = voice.WindowPrints(regions, wins, X)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, regions=np.array(regions).reshape(-1, 2), wins=np.array(wins).reshape(-1, 3), X=X)
    return wp


def energy(sid: str, cond: str) -> np.ndarray:
    """Frame energies (dB, 25 ms frames), exactly as voice.snr_estimate computes them."""
    path = CACHE / "energy" / cond / f"{sid}.npy"
    if path.exists():
        return np.load(path)
    x = common.load_audio(sid, cond)
    fr = 400
    n = len(x) // fr
    e = 10 * np.log10(np.mean(x[:n * fr].reshape(n, fr) ** 2, axis=1) + 1e-10).astype(np.float32)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, e)
    return e


def snr_from_energy(e: np.ndarray, regions) -> float:
    fr = 400
    n = len(e)
    if n < 20:
        return 99.0
    m = np.zeros(n + 1, dtype=bool)
    for a, b in regions:
        m[int(a * SR) // fr:int(b * SR) // fr + 1] = True
    m = m[:n]
    if m.sum() < 10:
        return 99.0
    return float(np.percentile(e[m], 80) - np.percentile(e, 15))


def window_quality(e: np.ndarray, wins) -> np.ndarray:
    """Local SNR (dB) of each window: its mean frame energy (power domain) vs the recording's quiet floor."""
    floor = np.percentile(e, 15)
    p = 10 ** (e / 10)
    q = np.zeros(len(wins))
    for k, (a, b, _) in enumerate(wins):
        i, j = int(a * SR) // 400, max(int(a * SR) // 400 + 1, int(b * SR) // 400)
        seg = p[i:j]
        q[k] = 10 * np.log10(seg.mean() + 1e-10) - floor if len(seg) else 0.0
    return q


# ----------------------------------------------------------------------------- clustering pieces
def cluster_linkage(X: np.ndarray, threshold: float, method: str = "average") -> np.ndarray:
    n = len(X)
    if n <= 1:
        return np.arange(n)
    if method == "average":
        return voice._cluster(X, threshold)  # the app's own
    if method.startswith("wardcap"):
        return cluster_ward_cap(X, threshold, float(method[7:]))
    from scipy.cluster.hierarchy import fcluster, linkage
    if method == "ward":
        Z = linkage(X, "ward")  # euclidean on unit vectors; threshold is a ward distance here
        return fcluster(Z, threshold, "distance") - 1
    if method == "centroid":
        Z = linkage(X, "centroid")  # euclidean distance between cluster means; threshold is that distance
        return fcluster(Z, threshold, "distance") - 1
    Z = linkage(X, method, metric="cosine")
    return fcluster(Z, 1 - threshold, "distance") - 1


def cluster_ward_cap(X: np.ndarray, th: float, cap: float) -> np.ndarray:
    """Ward-style clustering whose size term stops growing at `cap` windows per cluster.
    Merge cost = sqrt(2*mi*mj/(mi+mj)) * |mean_i - mean_j| with m = min(size, cap): small clusters merge readily
    (Ward), big clusters are compared by the distance between their mean voiceprints only, so the cut does not
    drift with recording length. Stops when the cheapest merge costs >= th."""
    n = len(X)
    labels = np.arange(n)
    if n <= 1:
        return labels
    S = X.astype(np.float64).copy()
    cnt = np.ones(n)
    G = S @ S.T
    sq = np.diag(G)
    D = np.sqrt(np.maximum(sq[:, None] + sq[None, :] - 2 * G, 0.0))
    np.fill_diagonal(D, np.inf)
    active = np.ones(n, dtype=bool)
    while True:
        i, j = np.unravel_index(np.argmin(D), D.shape)
        if not D[i, j] < th:
            break
        S[i] += S[j]
        cnt[i] += cnt[j]
        active[j] = False
        D[j, :] = np.inf
        D[:, j] = np.inf
        C = S / cnt[:, None]
        dist = np.linalg.norm(C - C[i], axis=1)
        m = np.minimum(cnt, cap)
        row = np.sqrt(2 * m[i] * m / (m[i] + m)) * dist
        row[~active] = np.inf
        row[i] = np.inf
        D[i, :] = row
        D[:, i] = row
        labels[labels == j] = i
    _, labels = np.unique(labels, return_inverse=True)
    return labels


def cluster_blocks(X: np.ndarray, wins, th_local: float, th_global: float, block: float) -> np.ndarray:
    """Two passes: cluster inside each `block`-second stretch, then cluster the block centroids."""
    mids = np.array([(a + b) / 2 for a, b, _ in wins])
    bid = (mids // block).astype(int)
    cents, owner = [], np.zeros(len(X), dtype=int)
    for b in np.unique(bid):
        idx = np.where(bid == b)[0]
        lab = voice._cluster(X[idx], th_local)
        for c in np.unique(lab):
            owner[idx[lab == c]] = len(cents)
            cents.append(voice.unit(X[idx[lab == c]].mean(axis=0)))
    C = np.stack(cents)
    top = voice._cluster(C, th_global)
    return top[owner]


def viterbi(S: np.ndarray, wins, pen: float, cross_gap: float = 0.0) -> np.ndarray:
    """Best label path: sum of similarities minus `pen` for every speaker change between neighbouring windows.
    Windows in different speech regions are only tied together when the gap is under `cross_gap` seconds."""
    n, k = S.shape
    out = np.zeros(n, dtype=int)
    start = 0
    for i in range(1, n + 1):
        brk = i == n or (wins[i][2] != wins[i - 1][2] and wins[i][0] - wins[i - 1][1] >= cross_gap)
        if not brk:
            continue
        seg = S[start:i]
        m = len(seg)
        back = np.zeros((m, k), dtype=int)
        cur = seg[0].copy()
        for t in range(1, m):
            stay = cur
            best = cur.max() - pen
            bi = int(cur.argmax())
            back[t] = np.where(stay >= best, np.arange(k), bi)
            cur = np.maximum(stay, best) + seg[t]
        lab = int(cur.argmax())
        for t in range(m - 1, -1, -1):
            out[start + t] = lab
            lab = back[t, lab]
        start = i
    return out


def median_labels(labels: np.ndarray, wins, width: int) -> np.ndarray:
    out = labels.copy()
    h = width // 2
    for k in range(len(labels)):
        lo, hi = k, k
        while lo > 0 and k - lo < h and wins[lo - 1][2] == wins[k][2]:
            lo -= 1
        while hi < len(labels) - 1 and hi - k < h and wins[hi + 1][2] == wins[k][2]:
            hi += 1
        if hi - lo + 1 < 3:
            continue
        vals, cnt = np.unique(labels[lo:hi + 1], return_counts=True)
        best = vals[cnt == cnt.max()]
        if labels[k] not in best:
            out[k] = best[0]
    return out


@dataclass
class Out:
    turns: list[tuple[float, float, int]]
    centroids: dict[int, np.ndarray]
    speech: dict[int, float]


def diarize_once(wp: voice.WindowPrints, th: float, o: dict, q: np.ndarray | None = None) -> Out:
    """voice._diarize_once with options (o). Defaults reproduce the app."""
    regions, wins, X = wp.regions, wp.wins, wp.X
    if not wins:
        return Out([], {}, {})
    hop = o.get("_hop", 0.75)
    n = len(wins)

    if o.get("nbr"):  # free "embedding averaging": blend each print with its neighbours in the same region
        a = o["nbr"]
        Xs = X.copy()
        for k in range(n):
            if k > 0 and wins[k - 1][2] == wins[k][2]:
                Xs[k] += a * X[k - 1]
            if k < n - 1 and wins[k + 1][2] == wins[k][2]:
                Xs[k] += a * X[k + 1]
        X = Xs / (np.linalg.norm(Xs, axis=1, keepdims=True) + 1e-9)

    # quality: weights for centroids, and/or leave the worst windows out of clustering
    w = np.ones(n)
    keep = np.ones(n, dtype=bool)
    if q is not None and o.get("qw"):
        lo, hi = o.get("qw_lo", 0.0), o.get("qw_hi", 15.0)
        w = np.clip((q - lo) / (hi - lo), 0.1, 1.0) ** o["qw"]
    if q is not None and o.get("qdrop") and n >= 8:
        keep = q >= np.percentile(q, 100 * o["qdrop"])
    if q is not None and o.get("qdrop_db") is not None and n >= 8:
        k2 = q >= o["qdrop_db"]
        if k2.sum() >= max(4, 0.3 * n):
            keep &= k2
    if o.get("short_out"):  # windows shorter than this (s) never seed clusters
        k2 = np.array([b - a >= o["short_out"] for a, b, _ in wins])
        if k2.sum() >= 4:
            keep &= k2
    ki = np.where(keep)[0]

    if o.get("block"):
        sub = cluster_blocks(X[ki], [wins[i] for i in ki], o.get("block_th", th), th if o.get("block_g") is None
                             else o["block_g"], o["block"])
    else:
        th_eff = th
        if o.get("linkage") == "ward" and o.get("ward_ref"):
            # Ward's merge cost grows with cluster size, so scale the cut with recording length
            th_eff = th * (len(ki) / o["ward_ref"]) ** o.get("ward_pow", 0.5)
        sub = cluster_linkage(X[ki], th_eff, o.get("linkage", "average"))
    labels = np.full(n, -1)
    labels[ki] = sub

    dur: dict[int, float] = {}
    for i in ki:
        s, e, _ = wins[i]
        dur[labels[i]] = dur.get(labels[i], 0.0) + min(e - s, hop)
    limit = max(config.MIN_SPEAKER_SECONDS, o.get("min_frac", 0.03) * sum(dur.values()))
    big = [c for c, d in dur.items() if d >= limit] or [max(dur, key=dur.get)]

    def cents_of(lab, mask):
        out = {}
        for c in big:
            m = (lab == c) & mask
            if m.any():
                out[c] = voice.unit((X[m] * w[m, None]).sum(axis=0))
        return out

    mask = keep.copy()
    for it in range(o.get("rounds", 3)):
        cents = cents_of(labels, mask)
        big = list(cents)
        C = np.stack([cents[c] for c in big])
        S = X @ C.T
        labels = np.array(big)[np.argmax(S, axis=1)]
        mask = np.ones(n, dtype=bool) if not o.get("keep_out") else keep
        if o.get("margin") and S.shape[1] > 1:
            # centroids only from windows that clearly belong to one voice (drops overlapped / unsure windows)
            ss = np.sort(S, axis=1)
            m2 = (ss[:, -1] - ss[:, -2]) >= o["margin"]
            if m2.sum() >= 0.3 * n:
                mask = mask & m2

    if o.get("final_cent"):  # one more assignment with centroids from the masked windows
        cents = cents_of(labels, mask)
        big = list(cents)
        C = np.stack([cents[c] for c in big])
        labels = np.array(big)[np.argmax(X @ C.T, axis=1)]

    sm = o.get("smooth", "aba")
    if sm == "aba":
        for k in range(1, n - 1):
            if wins[k - 1][2] == wins[k][2] == wins[k + 1][2] and labels[k - 1] == labels[k + 1] != labels[k]:
                labels[k] = labels[k - 1]
    elif sm == "median":
        labels = median_labels(labels, wins, int(o.get("median", 3)))
    elif sm == "viterbi":
        cents = {c: voice.unit((X[labels == c] * w[labels == c, None]).sum(axis=0)) for c in big if (labels == c).any()}
        big = list(cents)
        C = np.stack([cents[c] for c in big])
        labels = np.array(big)[viterbi(X @ C.T, wins, o.get("pen", 0.1), o.get("cross_gap", 0.0))]

    remap = {c: i for i, c in enumerate(sorted(set(labels.tolist()), key=lambda c: np.where(labels == c)[0][0]))}
    labels = np.array([remap[c] for c in labels])
    centroids = {c: voice.unit(X[labels == c].mean(axis=0)) for c in remap.values()}

    pieces: list[list] = []
    for ri, (rs, re_) in enumerate(regions):
        idx = [k for k, wn in enumerate(wins) if wn[2] == ri]
        if not idx:
            mid = (rs + re_) / 2
            k = min(range(n), key=lambda k: abs((wins[k][0] + wins[k][1]) / 2 - mid))
            if abs((wins[k][0] + wins[k][1]) / 2 - mid) < 3.0:
                pieces.append([rs, re_, int(labels[k])])
            continue
        cur_start, cur_label = rs, labels[idx[0]]
        for a, b in zip(idx, idx[1:]):
            if labels[b] != cur_label:
                cut = ((wins[a][0] + wins[a][1]) / 2 + (wins[b][0] + wins[b][1]) / 2) / 2
                pieces.append([cur_start, cut, int(cur_label)])
                cur_start, cur_label = cut, labels[b]
        pieces.append([cur_start, re_, int(cur_label)])

    turns: list[list] = []
    for p in pieces:
        if turns and turns[-1][2] == p[2] and p[0] - turns[-1][1] < MERGE_GAP and p[1] - turns[-1][0] <= MAX_SEGMENT:
            turns[-1][1] = p[1]
        else:
            turns.append(list(p))
    final = []
    for s0, e0, c in turns:
        s = s0
        while e0 - s > MAX_SEGMENT:
            final.append((s, s + MAX_SEGMENT, c))
            s += MAX_SEGMENT
        final.append((s, e0, c))
    speech = {c: 0.0 for c in centroids}
    for s, e, c in final:
        speech[c] += e - s
    return Out(final, centroids, speech)


# ----------------------------------------------------------------------------- the whole pipeline
@dataclass
class Feat:
    sid: str
    cond: str
    e: np.ndarray
    snr: float
    wps: dict = field(default_factory=dict)  # PCfg -> WindowPrints
    qs: dict = field(default_factory=dict)

    def wp(self, pc: PCfg) -> voice.WindowPrints:
        if pc not in self.wps:
            self.wps[pc] = prints(self.sid, self.cond, pc)
        return self.wps[pc]

    def q(self, pc: PCfg) -> np.ndarray:
        if pc not in self.qs:
            self.qs[pc] = window_quality(self.e, self.wp(pc).wins)
        return self.qs[pc]


_feats: dict = {}


def feat(sid: str, cond: str) -> Feat:
    if (sid, cond) not in _feats:
        e = energy(sid, cond)
        wp = prints(sid, cond)
        f = Feat(sid, cond, e, snr_from_energy(e, wp.regions))
        f.wps[PCfg()] = wp
        _feats[(sid, cond)] = f
    return _feats[(sid, cond)]


def diarize(f: Feat, o: dict) -> tuple[list, bool]:
    """voice.diarize (without the overlap notes) with options. Keys:
    snr_cut, th, noisy_th, noisy_share, pc (PCfg for all rooms), noisy_pc (PCfg in noisy rooms),
    noisy_o (dict of diarize_once options applied only in noisy rooms), plus diarize_once options."""
    noisy = f.snr < o.get("snr_cut", config.NOISY_SNR_DB)
    oo = dict(o)
    if noisy and o.get("noisy_o"):
        oo.update(o["noisy_o"])
    pc = oo.get("pc", PCfg())
    if noisy and oo.get("noisy_pc") is not None:
        pc = oo["noisy_pc"]
    wp = f.wp(pc)
    if o.get("_clip"):  # only the first _clip seconds of the recording (short-recording check)
        cl = o["_clip"]
        regs = [(a, min(b, cl)) for a, b in wp.regions if a < cl]
        idx = [k for k, wn in enumerate(wp.wins) if wn[1] <= cl + 1e-6]
        wp = voice.WindowPrints(regs, [wp.wins[k] for k in idx], wp.X[idx])
    oo["_hop"] = pc.hop
    needq = any(oo.get(k) for k in ("qw", "qdrop")) or oo.get("qdrop_db") is not None
    q = window_quality(f.e, wp.wins) if needq else None
    base_th = oo.get("th", config.CLUSTER_THRESHOLD)
    th = oo.get("noisy_th", config.NOISY_CLUSTER_THRESHOLD) if noisy else base_th
    d = diarize_once(wp, th, oo, q)

    t = th
    ward = str(oo.get("linkage", "")).startswith("ward")
    steps = 0
    while len(d.centroids) == 1 and ((not ward and t + 0.05 <= config.SPLIT_UP_TO + 1e-9) or (ward and steps < 4)):
        steps += 1
        t = t * 0.85 if ward else t + 0.05  # Ward's cut is a distance: smaller = stricter
        d2 = diarize_once(wp, t, oo, q)
        tot = sum(d2.speech.values()) or 1.0
        if len(d2.centroids) >= 2 and min(d2.speech.values()) / tot >= config.SPLIT_MIN_SHARE:
            d = d2
    if len(d.centroids) >= 2 and oo.get("linkage", "average") == "average":
        d2 = diarize_once(wp, base_th + 0.05, oo, q)
        tot = sum(d2.speech.values()) or 1.0
        if len(d2.centroids) > len(d.centroids) and min(d2.speech.values()) / tot >= config.SPLIT_MIN_SHARE:
            d = d2
    turns = d.turns
    if noisy and len(d.centroids) > 1 and oo.get("frag_share"):
        # Small voices that sound like a bigger one are pieces of that person: fold them in instead of dropping.
        tot = sum(d.speech.values()) or 1.0
        order = sorted(d.speech, key=d.speech.get)
        target = {}
        for c in order:
            if d.speech[c] / tot >= oo["frag_share"]:
                continue
            bigger = [k for k in d.centroids if d.speech[k] > d.speech[c] and k not in target]
            if not bigger:
                continue
            sims = [float(d.centroids[c] @ d.centroids[k]) for k in bigger]
            if max(sims) >= oo.get("frag_sim", 0.5):
                target[c] = bigger[int(np.argmax(sims))]
        if target:
            turns = [(a, b, target.get(c, c)) for a, b, c in turns]
            sp = {}
            for a, b, c in turns:
                sp[c] = sp.get(c, 0.0) + b - a
            d = Out(turns, {c: v for c, v in d.centroids.items() if c in sp}, sp)
    if noisy and len(d.centroids) > 1:
        tot = sum(d.speech.values()) or 1.0
        drop = {c for c, sec in d.speech.items() if sec / tot < oo.get("noisy_share", config.NOISY_MIN_SHARE)}
        if drop and len(drop) < len(d.centroids):
            turns = [t_ for t_ in turns if t_[2] not in drop]
    return turns, noisy


def add_overlaps(sid: str, cond: str, turns: list) -> list:
    """The app's overlap notes (quiet rooms only; the caller checks `noisy`), as voice.diarize adds them."""
    from app import overlap
    if len({t[2] for t in turns}) < 2:
        return turns
    x = common.load_audio(sid, cond)
    out = list(turns)
    for a, b, c in overlap.second_speakers(x, turns):
        mid = (a + b) / 2
        host = min(turns, key=lambda t: 0.0 if t[0] <= mid < t[1] else min(abs(t[0] - mid), abs(t[1] - mid)))
        if host[2] != c and host[0] - 0.5 <= mid <= host[1] + 0.5:
            out.append((a, b, c))
    return out


@dataclass
class Res:
    total: Score
    count_ok: int
    n: int
    per_file: dict  # sid -> Score
    noisy: int

    @property
    def wrong(self) -> float:
        return self.total.pct(self.total.conf1)

    @property
    def der(self) -> float:
        return 100 * self.total.der

    @property
    def miss(self) -> float:
        return self.total.pct(self.total.miss)

    @property
    def fa(self) -> float:
        return self.total.pct(self.total.fa)

    @property
    def cnt(self) -> float:
        return self.count_ok / self.n


_refs: dict = {}


def evaluate(ids: list[str], cond: str, o: dict, overlaps: bool = False) -> Res:
    total, ok, per, nz = None, 0, {}, 0
    for sid in ids:
        if sid not in _refs:
            _refs[sid] = (common.load_ref(sid), common.load_meta(sid)["duration"])
        ref, dur = _refs[sid]
        turns, noisy = diarize(feat(sid, cond), o)
        if o.get("_clip"):
            cl = o["_clip"]
            ref = [(a, min(b, cl), l) for a, b, l in ref if a < cl]
            turns = [(a, min(b, cl), l) for a, b, l in turns if a < cl]
            dur = min(dur, cl)
        nz += noisy
        if overlaps and not noisy:
            turns = add_overlaps(sid, cond, turns)
        s = score(ref, turns, dur)
        per[sid] = s
        total = s if total is None else total + s
        ok += abs(s.n_hyp - s.n_ref) <= 1
    return Res(total, ok, len(ids), per, nz)


def long_feats(ids: list[str], cond: str, group: int) -> list[tuple[Feat, list, float]]:
    """Pseudo-long recordings: `group` recordings played one after another (different people in each).
    Only a check of how a setting behaves on longer audio with more people; made from cached prints."""
    out = []
    for g0 in range(0, len(ids) - group + 1, group):
        off, regs, wins, Xs, es, ref = 0.0, [], [], [], [], []
        for sid in ids[g0:g0 + group]:
            f = feat(sid, cond)
            wp = f.wp(PCfg())
            dur = common.load_meta(sid)["duration"]
            r0 = len(regs)
            regs += [(a + off, b + off) for a, b in wp.regions]
            wins += [(a + off, b + off, r + r0) for a, b, r in wp.wins]
            Xs.append(wp.X)
            n = int(round(dur * SR / 400))
            es.append(np.pad(f.e, (0, max(0, n - len(f.e))), constant_values=float(np.percentile(f.e, 15)))[:n])
            ref += [(a + off, b + off, f"{sid}:{l}") for a, b, l in common.load_ref(sid)]
            off += n * 400 / SR
        e = np.concatenate(es)
        wp = voice.WindowPrints(regs, wins, np.concatenate(Xs))
        F = Feat("+".join(ids[g0:g0 + group]), cond, e, snr_from_energy(e, regs))
        F.wps[PCfg()] = wp
        out.append((F, ref, off))
    return out


def evaluate_long(ids: list[str], cond: str, o: dict, group: int) -> Res:
    total, ok, per, nz = None, 0, {}, 0
    key = (tuple(ids), cond, group)
    if key not in _refs:
        _refs[key] = long_feats(ids, cond, group)
    for F, ref, dur in _refs[key]:
        turns, noisy = diarize(F, o)
        nz += noisy
        s = score(ref, turns, dur)
        per[F.sid] = s
        total = s if total is None else total + s
        ok += abs(s.n_hyp - s.n_ref) <= 1
    return Res(total, ok, len(_refs[key]), per, nz)
