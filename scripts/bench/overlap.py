"""Overlap detection with pyannote segmentation-3.0 (MIT) run through onnxruntime, plus helpers to add the
second speaker to WhoSaid's single-speaker turns.

segmentation-3.0 looks at 10 s of audio and outputs, every ~17 ms, a probability over 7 "powerset" classes for
up to 3 local speakers: [nobody, A, B, C, A+B, A+C, B+C]. Overlap probability = P(A+B)+P(A+C)+P(B+C).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

import common

SR = common.SR
WIN = 160000                  # 10 s
FSHIFT = 270 / SR             # frame shift (s)
FOFF = 991 / 2 / SR           # receptive-field centre of frame 0
POWERSET = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [1, 0, 1], [0, 1, 1]], dtype=bool)

_sess = None


def _session(model: str | None = None):
    global _sess
    if _sess is None:
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.intra_op_num_threads = 4
        path = model or str(common.DATA / "models" / "sherpa-onnx-pyannote-segmentation-3-0" / "model.onnx")
        _sess = ort.InferenceSession(path, o, providers=["CPUExecutionProvider"])
    return _sess


@dataclass
class Seg:
    starts: np.ndarray        # chunk start times (s)
    logp: np.ndarray          # (chunks, frames, 7) log-probabilities
    times: np.ndarray         # global frame times (s)
    p_ov: np.ndarray          # averaged overlap probability per global frame
    p_sp: np.ndarray          # averaged speech probability per global frame


def segment(x: np.ndarray, step: float = 2.5, batch: int = 16) -> Seg:
    s = _session()
    n = len(x)
    starts = np.arange(0, max(1, n - WIN) + 1, int(step * SR))
    if len(starts) == 0 or starts[-1] + WIN < n:
        starts = np.append(starts, max(0, n - WIN))
    chunks = np.stack([np.pad(x[a:a + WIN], (0, max(0, WIN - len(x[a:a + WIN])))) for a in starts]).astype(np.float32)
    outs = [s.run(None, {"x": chunks[i:i + batch, None, :]})[0] for i in range(0, len(chunks), batch)]
    logp = np.concatenate(outs)
    nf = logp.shape[1]
    total = int(np.ceil(n / SR / FSHIFT)) + 1
    times = np.arange(total) * FSHIFT + FOFF
    acc_ov, acc_sp, cnt = np.zeros(total), np.zeros(total), np.zeros(total)
    p = np.exp(logp)
    for c, a in enumerate(starts):
        g0 = int(round(a / SR / FSHIFT))
        idx = np.arange(nf) + g0
        ok = idx < total
        acc_ov[idx[ok]] += p[c, ok, 4:].sum(-1)
        acc_sp[idx[ok]] += 1 - p[c, ok, 0]
        cnt[idx[ok]] += 1
    cnt[cnt == 0] = 1
    return Seg(starts / SR, logp, times, acc_ov / cnt, acc_sp / cnt)


def regions(prob: np.ndarray, times: np.ndarray, on: float, off: float, min_dur: float, fill: float = 0.1):
    """Hysteresis thresholding -> list of (start, end)."""
    out, active, s = [], False, 0.0
    for t, p in zip(times, prob):
        if not active and p >= on:
            active, s = True, t - FSHIFT / 2
        elif active and p < off:
            active = False
            out.append([s, t - FSHIFT / 2])
    if active:
        out.append([s, times[-1]])
    merged = []
    for r in out:
        if merged and r[0] - merged[-1][1] < fill:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    return [(a, b) for a, b in merged if b - a >= min_dur]


def _label_at(turns, t):
    for s, e, l in turns:
        if s <= t < e:
            return l
    return None


def _local_map(seg: Seg, c: int, turns) -> dict[int, object]:
    """Map the chunk's 3 local speakers to global labels by co-occurrence with the exclusive base turns."""
    act = POWERSET[np.argmax(seg.logp[c], axis=-1)]  # (frames, 3)
    ft = seg.starts[c] + np.arange(act.shape[0]) * FSHIFT + FOFF
    votes: dict[int, dict] = {k: {} for k in range(3)}
    single = act.sum(1) == 1
    for f in np.where(single)[0]:
        g = _label_at(turns, ft[f])
        if g is None:
            continue
        k = int(np.argmax(act[f]))
        votes[k][g] = votes[k].get(g, 0) + 1
    out = {}
    for k, v in votes.items():
        if v:
            g, n = max(v.items(), key=lambda kv: kv[1])
            if n >= 5:  # ~85 ms of evidence
                out[k] = g
    return out


def add_second_speaker(turns: list, seg: Seg, on: float = 0.5, off: float | None = None, min_ov: float = 0.25,
                       sec: str = "local", near: float = 3.0) -> list:
    """Return turns plus extra turns for the second speaker inside detected overlap regions."""
    off = on if off is None else off
    extra = []
    for a, b in regions(seg.p_ov, seg.times, on, off, min_ov):
        mid = (a + b) / 2
        primary = _label_at(turns, mid)
        second = None
        if sec == "local":
            c = int(np.argmin(np.abs(seg.starts + 5.0 - mid)))
            m = _local_map(seg, c, turns)
            fa = max(0, int((a - seg.starts[c] - FOFF) / FSHIFT))
            fb = min(seg.logp.shape[1], int((b - seg.starts[c] - FOFF) / FSHIFT) + 1)
            if fb > fa:
                cls = np.argmax(seg.logp[c, fa:fb].mean(0)[4:]) + 4
                pair = [m.get(k) for k in np.where(POWERSET[cls])[0]]
                cand = [g for g in pair if g is not None and g != primary]
                if cand:
                    second = cand[0]
                if primary is None and len({g for g in pair if g is not None}) == 2:
                    primary, second = pair
        if second is None:  # nearest other speaker in time
            best = None
            for s, e, l in turns:
                if l == primary:
                    continue
                d = 0.0 if s <= mid < e else min(abs(s - b), abs(a - e))
                if d <= near and (best is None or d < best[0]):
                    best = (d, l)
            second = best[1] if best else None
        if second is not None:
            extra.append((a, b, second))
        if primary is not None and _label_at(turns, a) is None and _label_at(turns, b - 1e-3) is None:
            extra.append((a, b, primary))
    return list(turns) + extra
