"""Frame-level diarization scoring (10 ms frames, no collar, overlapped speech counted).

DER = (missed + false alarm + confusion) / reference speech, with the best one-to-one mapping between
reference and hypothesis speakers (Hungarian). Also reports how well overlapped speech is detected.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

FRAME = 0.01


def _matrix(turns: list[tuple[float, float, object]], n_frames: int) -> tuple[np.ndarray, list]:
    labels = sorted({t[2] for t in turns}, key=str)
    idx = {l: i for i, l in enumerate(labels)}
    m = np.zeros((n_frames, max(1, len(labels))), dtype=bool)
    for s, e, l in turns:
        a, b = int(round(s / FRAME)), int(round(e / FRAME))
        m[max(0, a):min(n_frames, b), idx[l]] = True
    return m, labels


@dataclass
class Score:
    ref_speech: float  # seconds of reference speech (overlap counted per speaker)
    miss: float
    fa: float
    conf: float
    conf1: float      # confusion where WhoSaid shows one speaker: "wrong name on a line"
    ov_tp: float
    ov_ref: float
    ov_hyp: float
    n_ref: int
    n_hyp: int

    def __add__(self, o: "Score") -> "Score":
        return Score(*(getattr(self, f) + getattr(o, f) for f in self.__dataclass_fields__))

    @property
    def der(self) -> float:
        return (self.miss + self.fa + self.conf) / max(self.ref_speech, 1e-9)

    def pct(self, x: float) -> float:
        return 100 * x / max(self.ref_speech, 1e-9)

    @property
    def ov_p(self) -> float:
        return self.ov_tp / self.ov_hyp if self.ov_hyp else 0.0

    @property
    def ov_r(self) -> float:
        return self.ov_tp / self.ov_ref if self.ov_ref else 0.0

    @property
    def ov_f1(self) -> float:
        p, r = self.ov_p, self.ov_r
        return 2 * p * r / (p + r) if p + r else 0.0


def score(ref: list[tuple[float, float, object]], hyp: list[tuple[float, float, object]], duration: float) -> Score:
    n = int(np.ceil(duration / FRAME)) + 1
    R, _ = _matrix(ref, n)
    H, _ = _matrix(hyp, n) if hyp else (np.zeros((n, 1), dtype=bool), [])
    nr, nh = R.sum(1), H.sum(1)
    # Best mapping: maximise frames where a mapped pair is active together.
    co = R.T.astype(np.float32) @ H.astype(np.float32)
    ri, hi = linear_sum_assignment(-co)
    correct = np.zeros(n)
    for a, b in zip(ri, hi):
        correct += R[:, a] & H[:, b]
    miss = np.maximum(nr - nh, 0).sum()
    fa = np.maximum(nh - nr, 0).sum()
    conf_f = np.minimum(nr, nh) - correct
    conf, conf1 = conf_f.sum(), conf_f[nh <= 1].sum()
    ro, ho = nr >= 2, nh >= 2
    return Score(nr.sum() * FRAME, miss * FRAME, fa * FRAME, conf * FRAME, conf1 * FRAME,
                 (ro & ho).sum() * FRAME, ro.sum() * FRAME, ho.sum() * FRAME,
                 int((R.sum(0) > 0).sum()), int((H.sum(0) > 0).sum()) if hyp else 0)
