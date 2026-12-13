"""Overlapped speech: who else was talking at the same time.

pyannote segmentation-3.0 (MIT, bundled as models/segmentation.onnx, run with onnxruntime on CPU) looks at 10 s of
audio and, every ~17 ms, gives the probability of 7 "powerset" classes for up to 3 local speakers:
[nobody, A, B, C, A+B, A+C, B+C]. Overlap probability = P(A+B) + P(A+C) + P(B+C).

WhoSaid keeps its own one-speaker-at-a-time turns (they decide the name on each line). Inside a detected overlap,
the *second* speaker is found by mapping the segmentation model's local speakers to WhoSaid's speakers (by where
they agree on single-speaker frames), falling back to the nearest other speaker in time. Benchmarked on Indic
DiarBench in scripts/bench (see docs/benchmark.md).
"""
from __future__ import annotations

import threading

import numpy as np

from . import config

SR = 16000
WIN = 160000                  # 10 s per model call
STEP = int(2.5 * SR)          # chunk hop
FSHIFT = 270 / SR             # frame shift (s)
FOFF = 991 / 2 / SR           # centre of the first frame's receptive field (s)
POWERSET = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [1, 0, 1], [0, 1, 1]], dtype=bool)

_lock = threading.Lock()
_sess = None


def _session():
    global _sess
    with _lock:
        if _sess is None:
            import onnxruntime as ort
            o = ort.SessionOptions()
            o.intra_op_num_threads = config.VOICE_THREADS
            o.inter_op_num_threads = 1
            o.enable_cpu_mem_arena = False  # give memory back after each call (small servers have ~512 MB)
            _sess = ort.InferenceSession(str(config.MODELS_DIR / "segmentation.onnx"), o,
                                         providers=["CPUExecutionProvider"])
        return _sess


def available() -> bool:
    return config.OVERLAP and (config.MODELS_DIR / "segmentation.onnx").exists()


def _segment(x: np.ndarray, batch: int = 1):
    # One 10 s chunk per call: the first layer filters raw audio, so a batch of 8 needs ~400 MB of activations.
    """Run the model over overlapping 10 s chunks. Returns chunk starts (s), log-probs, frame times, P(overlap)."""
    s = _session()
    n = len(x)
    starts = list(range(0, max(1, n - WIN) + 1, STEP))
    if starts[-1] + WIN < n:
        starts.append(n - WIN)
    logp = []
    for i in range(0, len(starts), batch):
        chunk = np.stack([np.pad(x[a:a + WIN], (0, max(0, WIN - len(x[a:a + WIN])))) for a in starts[i:i + batch]])
        logp.append(s.run(None, {"x": chunk[:, None, :].astype(np.float32)})[0])
    logp = np.concatenate(logp)
    nf = logp.shape[1]
    total = int(np.ceil(n / SR / FSHIFT)) + 1
    acc, cnt = np.zeros(total), np.zeros(total)
    p_ov = np.exp(logp[:, :, 4:]).sum(-1)
    for c, a in enumerate(starts):
        idx = np.arange(nf) + int(round(a / SR / FSHIFT))
        ok = idx < total
        acc[idx[ok]] += p_ov[c, ok]
        cnt[idx[ok]] += 1
    times = np.arange(total) * FSHIFT + FOFF
    return np.array(starts) / SR, logp, times, acc / np.maximum(cnt, 1)


def _regions(prob, times, on, min_dur, fill=0.1):
    out, active, s = [], False, 0.0
    for t, p in zip(times, prob):
        if not active and p >= on:
            active, s = True, t - FSHIFT / 2
        elif active and p < on:
            active = False
            out.append([s, t - FSHIFT / 2])
    if active:
        out.append([s, float(times[-1])])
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


def _local_map(starts, logp, c, turns) -> dict:
    """Map the chunk's local speakers to WhoSaid speakers by agreement on single-speaker frames."""
    act = POWERSET[np.argmax(logp[c], axis=-1)]
    ft = starts[c] + np.arange(act.shape[0]) * FSHIFT + FOFF
    votes: dict[int, dict] = {k: {} for k in range(3)}
    for f in np.where(act.sum(1) == 1)[0]:
        g = _label_at(turns, ft[f])
        if g is not None:
            k = int(np.argmax(act[f]))
            votes[k][g] = votes[k].get(g, 0) + 1
    out = {}
    for k, v in votes.items():
        if v:
            g, n = max(v.items(), key=lambda kv: kv[1])
            if n >= 5:
                out[k] = g
    return out


def second_speakers(x: np.ndarray, turns: list[tuple[float, float, int]]) -> list[tuple[float, float, int]]:
    """(start, end, speaker) for the extra speaker inside each overlap. `turns` are WhoSaid's own turns."""
    if not turns or len(x) < SR:
        return []
    starts, logp, times, p_ov = _segment(x)
    extra = []
    for a, b in _regions(p_ov, times, config.OVERLAP_ON, config.MIN_OVERLAP):
        mid = (a + b) / 2
        primary = _label_at(turns, mid)
        second = None
        c = int(np.argmin(np.abs(starts + 5.0 - mid)))
        m = _local_map(starts, logp, c, turns)
        fa = max(0, int((a - starts[c] - FOFF) / FSHIFT))
        fb = min(logp.shape[1], int((b - starts[c] - FOFF) / FSHIFT) + 1)
        if fb > fa:
            cls = int(np.argmax(logp[c, fa:fb].mean(0)[4:])) + 4
            cand = [m.get(k) for k in np.where(POWERSET[cls])[0]]
            cand = [g for g in cand if g is not None and g != primary]
            if cand:
                second = cand[0]
        if second is None:  # nearest other speaker within 3 s
            best = None
            for s, e, l in turns:
                if l != primary:
                    d = 0.0 if s <= mid < e else min(abs(s - b), abs(a - e))
                    if d <= 3.0 and (best is None or d < best[0]):
                        best = (d, l)
            second = best[1] if best else None
        if second is not None and primary is not None:
            extra.append((round(a, 2), round(b, 2), int(second)))
    return extra
