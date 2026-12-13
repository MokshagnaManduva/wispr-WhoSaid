"""Registered-voice check: does the right person get auto-named, and how often is a wrong person auto-named?

For each recording: every reference speaker with >= 4 s of non-overlapped speech in the first half is enrolled
(app.voice.enrolment_voiceprint on up to 12 s of their speech). The second half is diarized with the given
settings, every found speaker is matched with app.voice.match_speakers (the app's AUTO/MAYBE thresholds), and
each found speaker is mapped to the reference speaker it overlaps most.

  python enrol_eval.py --cond clean,babble5 --grid cluster=0.4 --grid cluster=0.35,split2=0.6,snr_cut=14
"""
from __future__ import annotations

import argparse

import numpy as np

import common
import systems
from app import config, voice

SR = common.SR


def exclusive_speech(ref, who, a, b):
    """Non-overlapped intervals of speaker `who` inside [a, b)."""
    others = [(s, e) for s, e, w in ref if w != who]
    out = []
    for s, e, w in ref:
        if w != who or e <= a or s >= b:
            continue
        s, e = max(s, a), min(e, b)
        cuts = [(s, e)]
        for os_, oe in others:
            nxt = []
            for cs, ce in cuts:
                if oe <= cs or os_ >= ce:
                    nxt.append((cs, ce))
                    continue
                if os_ > cs:
                    nxt.append((cs, os_))
                if oe < ce:
                    nxt.append((oe, ce))
            cuts = nxt
        out += [c for c in cuts if c[1] - c[0] > 0.3]
    return out


def run(cond: str, params: dict, ids: list[str], enrol_same: bool = False) -> dict:
    tot = {"enrolled": 0, "auto_ok": 0, "maybe_ok": 0, "auto_wrong": 0, "maybe_wrong": 0}
    for sid in ids:
        meta = common.load_meta(sid)
        x_clean = common.load_audio(sid, cond if enrol_same else "clean")
        x = common.load_audio(sid, cond)
        ref = common.load_ref(sid)
        half = meta["duration"] / 2
        people = []
        for who in sorted({w for _, _, w in ref}):
            iv = exclusive_speech(ref, who, 0, half)
            if sum(e - s for s, e in iv) < 4:
                continue
            clip = np.concatenate([x_clean[int(s * SR):int(e * SR)] for s, e in iv])[:12 * SR]
            try:
                people.append((who, [voice.enrolment_voiceprint(clip)]))
            except ValueError:
                continue
        if not people:
            continue
        x2 = x[int(half * SR):]
        turns = systems.SEGMENTERS["B0"](x2, **params)
        if not turns:
            continue
        # Voiceprint per found speaker = mean of its turns' window prints, like the app's centroids.
        cents = {}
        for c in {t[2] for t in turns}:
            segs = [x2[int(a * SR):int(b * SR)] for a, b, cc in turns if cc == c and b - a >= 0.5]
            if segs:
                cents[c] = voice.unit(np.mean([voice.embed(s[:int(3 * SR)]) for s in segs[:30]], axis=0))
        idx = {w: i for i, (w, _) in enumerate(people)}
        matches = voice.match_speakers(cents, [(i, p) for i, (_, p) in enumerate(people)])
        ref2 = [(s - half, e - half, w) for s, e, w in ref if e > half]
        for c, m in matches.items():
            # Which reference speaker is this found speaker mostly?
            ov = {}
            for a, b, cc in turns:
                if cc != c:
                    continue
                for s, e, w in ref2:
                    o = min(b, e) - max(a, s)
                    if o > 0:
                        ov[w] = ov.get(w, 0) + o
            truth = max(ov, key=ov.get) if ov else None
            if m.person_id is None:
                continue
            ok = truth is not None and idx.get(truth) == m.person_id
            key = ("auto_" if m.status == "known" else "maybe_") + ("ok" if ok else "wrong")
            tot[key] += 1
        tot["enrolled"] += sum(1 for w, _ in people if any(w == w2 for _, _, w2 in ref2))
    return tot


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--cond", default="clean")
    ap.add_argument("--enrol-same", action="store_true", help="enrol in the same noisy room")
    ap.add_argument("--grid", action="append", default=[], help="k=v,k=v settings; repeat for each setting")
    a = ap.parse_args()
    ids = common.sets()[a.set]
    for g in a.grid or [""]:
        params = {}
        for kv in filter(None, g.split(",")):
            k, v = kv.split("=")
            params[k] = float(v)
        for cond in a.cond.split(","):
            t = run(cond, params, ids, a.enrol_same)
            n = max(t["enrolled"], 1)
            print(f"{cond:8s} {g:40s} enrolled {t['enrolled']:3d}  auto-named right {100*t['auto_ok']/n:5.1f}%  "
                  f"suggested right {100*t['maybe_ok']/n:5.1f}%  auto-named WRONG {t['auto_wrong']:2d}  "
                  f"suggested wrong {t['maybe_wrong']:2d}   (AUTO {config.AUTO_MATCH}, MAYBE {config.MAYBE_MATCH})",
                  flush=True)


if __name__ == "__main__":
    main()
