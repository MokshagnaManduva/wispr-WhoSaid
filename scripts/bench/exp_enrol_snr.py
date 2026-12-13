"""Registered-voice experiment, step 1c: the app's room estimate (voice.snr_estimate) for a registration-like
clip of every enrolled person in every condition: 12 s of continuous audio from 1 s before their first turn of
>= 2 s (pauses and the room floor included, like a real reading; same recipe as docs/benchmark.md
"Registration in noise"). Saved to cache/exp_enrol/snr.pkl as {(sample, who): {condition: dB}}.
"""
from __future__ import annotations

import pickle

import common
from app import voice
from exp_enrol_extract import CONDS, OUT, SR


def main() -> None:
    out = {}
    for set_name in ("dev", "test"):
        for sid in common.sets()[set_name]:
            d = pickle.load(open(OUT / f"{sid}.pkl", "rb"))
            ref = common.load_ref(sid)
            audio = {c: common.load_audio(sid, c) for c in CONDS}
            for who in d["people"]:
                turns = [(s, e) for s, e, w in ref if w == who]
                first = next((t for t in turns if t[1] - t[0] >= 2), turns[0])
                a = max(0.0, first[0] - 1.0)
                out[(sid, who)] = {}
                for c in CONDS:
                    clip = audio[c][int(a * SR):int((a + 12) * SR)]
                    out[(sid, who)][c] = float(voice.snr_estimate(clip, voice.speech_regions(clip)))
            print(sid, flush=True)
    pickle.dump(out, open(OUT / "snr.pkl", "wb"))
    import numpy as np
    for c in CONDS:
        v = np.array([x[c] for x in out.values()])
        print(f"{c:8s} min {v.min():.1f} median {np.median(v):.1f} max {v.max():.1f}  share >= 14 dB: {100 * np.mean(v >= 14):.0f}%")


if __name__ == "__main__":
    main()
