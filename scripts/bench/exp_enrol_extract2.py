"""Registered-voice experiment, step 1b: babble augmentation with voices that never appear in the test conditions.

noise.py builds the babble5 and hall conditions from the pool recordings, so registration-time babble drawn from
the same pool (aug "bab5", "revbab" in exp_enrol_extract.py) shares voices with the test noise: that can both
inflate right matches and create wrong ones. Here the babble comes from the OTHER set's clean recordings
(dev people get babble made of test-set recordings and the reverse): aug "bab5x", "revbabx", and a second
echo-only take "rev2". Adds to the cached pickles.
"""
from __future__ import annotations

import os
import pickle
import zlib

os.environ.setdefault("VOICE_THREADS", "3")

import numpy as np

import common
import noise
from exp_enrol_extract import OUT, SR, add_reverb, speech_of, win_vecs
from enrol_eval import exclusive_speech

_src: dict = {}


def babble_other(n: int, rng, set_name: str) -> np.ndarray:
    other = "test" if set_name == "dev" else "dev"
    if other not in _src:
        _src[other] = [common.load_audio(s) for s in common.sets()[other]]
    out = np.zeros(n, dtype=np.float32)
    for i in rng.choice(len(_src[other]), size=int(rng.integers(5, 8)), replace=False):
        y = noise.fit(_src[other][i], n, rng)
        out += y / (np.sqrt(np.mean(y ** 2)) + 1e-9)
    return out


def main() -> None:
    for set_name in ("dev", "test"):
        for sid in common.sets()[set_name]:
            f = OUT / f"{sid}.pkl"
            d = pickle.load(open(f, "rb"))
            if all("rev2" in p["aug"] for p in d["people"].values()):
                continue
            ref = common.load_ref(sid)
            x = common.load_audio(sid)
            half = common.load_meta(sid)["duration"] / 2
            for who, p in d["people"].items():
                iv = exclusive_speech(ref, who, 0, half)
                sp = speech_of(np.concatenate([x[int(s * SR):int(e * SR)] for s, e in iv])[:12 * SR])
                rng = np.random.default_rng(zlib.crc32(f"aug2/{sid}/{who}".encode()))
                level = float(np.sqrt(np.mean(sp ** 2)) + 1e-9)
                clip = lambda y: (y / np.max(np.abs(y)) * 0.95 if np.max(np.abs(y)) > 0.99 else y).astype(np.float32)
                p["aug"]["bab5x"] = win_vecs(clip(sp + noise.at_snr(babble_other(len(sp), rng, set_name), level, 5)))
                p["aug"]["revbabx"] = win_vecs(clip(add_reverb(sp, rng) + noise.at_snr(babble_other(len(sp), rng, set_name), level, 10)))
                p["aug"]["rev2"] = win_vecs(clip(add_reverb(sp, rng)))
            tmp = f.with_suffix(".tmp")
            pickle.dump(d, open(tmp, "wb"))
            tmp.rename(f)
            print(set_name, sid, flush=True)


if __name__ == "__main__":
    main()
