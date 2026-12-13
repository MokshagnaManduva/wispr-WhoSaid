"""Registered-voice experiment, step 1: compute and cache every voiceprint the policies need.

Protocol = enrol_eval.py (enrol from the first half of a recording, match in the second half), but the
voiceprints are saved so that many enrolment / matching policies can be compared offline (exp_enrol_eval.py).

Per recording, cached in $BENCH_DATA/cache/exp_enrol/<sample>.pkl:
  people[who]:
    cond[c]        window prints of a 12 s enrolment clip cut from condition c (the app's enrolment_voiceprint)
    aug[a]         window prints of the CLEAN clip's speech with noise/echo added at registration time
    len[(c, n)]    window prints with only n seconds of speech (c = clean | hall)
    avail          seconds of non-overlapped speech in the first half
  test[c]:         found speakers in the second half of condition c: centroid, true speaker, seconds, room SNR
Cohort (other voices, from the pool recordings: no dev/test speaker): cache/exp_enrol/cohort.pkl

  python exp_enrol_extract.py            # dev + test + cohort
"""
from __future__ import annotations

import os
import pickle
import sys
import zlib

os.environ.setdefault("VOICE_THREADS", "3")

import numpy as np
import soundfile as sf

import common
import noise
import systems
from app import voice
from enrol_eval import exclusive_speech

SR = common.SR
OUT = common.DATA / "cache" / "exp_enrol"
CONDS = ["clean", "noise10", "noise5", "noise0", "babble5", "hall"]
PARAMS = {"cluster": 0.35, "split2": 0.6, "snr_cut": 14.0}   # the app's settings, as in docs/benchmark.md
LENGTHS = [5, 10, 15, 20]
AUGS = ["dem10", "dem5", "bab5", "rev", "revbab", "pink5", "revpink"]


def win_vecs(speech: np.ndarray) -> np.ndarray:
    """Window prints exactly as app.voice.enrolment_voiceprint makes them (3 s windows, 1.5 s hop)."""
    vecs = [voice.embed(speech[i:i + int(3 * SR)]) for i in range(0, max(1, len(speech) - SR), int(1.5 * SR))]
    return np.stack([v for v in vecs if v.size])


def speech_of(clip: np.ndarray) -> np.ndarray | None:
    regions = voice.speech_regions(clip)
    sp = np.concatenate([clip[int(s * SR):int(e * SR)] for s, e in regions]) if regions else clip
    return sp if len(sp) >= 2 * SR else None


# ---------- augmentation applied at registration time (different noise takes from the test conditions) ----------
_demand: dict = {}


def demand_other(env: str) -> np.ndarray:
    """A different microphone channel (ch09) from the one used to build the test conditions (ch01)."""
    if env not in _demand:
        x, sr = sf.read(common.DATA / "demand" / env / "ch09.wav", dtype="float32")
        assert sr == SR
        _demand[env] = x
    return _demand[env]


def synth_ir(rng: np.random.Generator) -> np.ndarray:
    """Synthetic room impulse response: direct path + exponentially decaying noise tail (no room simulator)."""
    rt60 = rng.uniform(0.4, 1.0)
    n = int(rt60 * SR)
    t = np.arange(n) / SR
    tail = rng.standard_normal(n) * np.exp(-6.9 * t / rt60)
    tail[:int(0.004 * SR)] = 0
    drr_db = rng.uniform(-3, 6)                       # direct-to-reverberant ratio
    tail *= 10 ** (-drr_db / 20) / (np.sqrt(np.sum(tail ** 2)) + 1e-9)
    ir = tail
    ir[0] = 1.0
    return ir.astype(np.float32)


def add_reverb(x: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    from scipy.signal import fftconvolve
    y = fftconvolve(x, synth_ir(rng))[:len(x)].astype(np.float32)
    return y * (np.sqrt(np.mean(x ** 2)) / (np.sqrt(np.mean(y ** 2)) + 1e-9))


def pink(n: int, rng: np.random.Generator) -> np.ndarray:
    f = np.fft.rfftfreq(n, 1 / SR)
    spec = (rng.standard_normal(len(f)) + 1j * rng.standard_normal(len(f))) / np.sqrt(np.maximum(f, 20))
    return np.fft.irfft(spec, n).astype(np.float32)


def augment(speech: np.ndarray, kind: str, seed: str) -> np.ndarray:
    rng = np.random.default_rng(zlib.crc32(f"aug/{kind}/{seed}".encode()))
    level = float(np.sqrt(np.mean(speech ** 2)) + 1e-9)
    n = len(speech)
    dem = lambda snr: noise.at_snr(noise.fit(demand_other(noise.DEMAND_ENVS[int(rng.integers(5))]), n, rng), level, snr)
    if kind == "dem10":
        y = speech + dem(10)
    elif kind == "dem5":
        y = speech + dem(5)
    elif kind == "bab5":
        y = speech + noise.at_snr(noise.babble(n, rng), level, 5)
    elif kind == "rev":
        y = add_reverb(speech, rng)
    elif kind == "revbab":
        y = add_reverb(speech, rng) + noise.at_snr(noise.babble(n, rng), level, 10)
    elif kind == "pink5":
        y = speech + noise.at_snr(pink(n, rng), level, 5)
    elif kind == "revpink":
        y = add_reverb(speech, rng) + noise.at_snr(pink(n, rng), level, 10)
    else:
        raise ValueError(kind)
    peak = float(np.max(np.abs(y)))
    return (y / peak * 0.95 if peak > 0.99 else y).astype(np.float32)


# ---------- per recording ----------
def do_recording(sid: str) -> dict:
    meta = common.load_meta(sid)
    ref = common.load_ref(sid)
    half = meta["duration"] / 2
    audio = {c: common.load_audio(sid, c) for c in CONDS}
    people = {}
    for who in sorted({w for _, _, w in ref}):
        iv = exclusive_speech(ref, who, 0, half)
        avail = sum(e - s for s, e in iv)
        if avail < 4:
            continue
        cut = lambda c: np.concatenate([audio[c][int(s * SR):int(e * SR)] for s, e in iv])
        p = {"avail": avail, "cond": {}, "aug": {}, "len": {}}
        for c in CONDS:
            sp = speech_of(cut(c)[:12 * SR])
            p["cond"][c] = None if sp is None else win_vecs(sp)
        if p["cond"]["clean"] is None:
            continue
        sp_clean = speech_of(cut("clean")[:12 * SR])
        for a in AUGS:
            p["aug"][a] = win_vecs(augment(sp_clean, a, f"{sid}/{who}"))
        for c in ("clean", "hall"):
            for n in LENGTHS:
                if avail >= n:
                    sp = speech_of(cut(c)[:n * SR])
                    p["len"][(c, n)] = None if sp is None else win_vecs(sp)
        people[who] = p
    test = {}
    ref2 = [(s - half, e - half, w) for s, e, w in ref if e > half]
    for c in CONDS:
        x2 = audio[c][int(half * SR):]
        turns = systems.SEGMENTERS["B0"](x2, **PARAMS)
        regions = systems._prints(x2).regions
        spk = {}
        for k in sorted({t[2] for t in turns}):
            segs = [x2[int(a * SR):int(b * SR)] for a, b, kk in turns if kk == k and b - a >= 0.5]
            if not segs:
                continue
            ov = {}
            for a, b, kk in turns:
                if kk != k:
                    continue
                for s, e, w in ref2:
                    o = min(b, e) - max(a, s)
                    if o > 0:
                        ov[w] = ov.get(w, 0) + o
            spk[int(k)] = {
                "cent": voice.unit(np.mean([voice.embed(s[:int(3 * SR)]) for s in segs[:30]], axis=0)),
                "truth": max(ov, key=ov.get) if ov else None,
                "secs": float(sum(b - a for a, b, kk in turns if kk == k)),
            }
        test[c] = {"spk": spk, "snr": float(voice.snr_estimate(x2, regions))}
    return {"people": people, "test": test, "present": sorted({w for _, _, w in ref2}),
            "meta": {k: v for k, v in meta.items() if k != "turns"}}


def do_cohort() -> dict:
    """One voice per pool speaker with >= 6 s of non-overlapped speech: clean print + a 'noisy room' print."""
    import json
    out = {}
    for p in sorted((common.DATA / "pool").glob("*.wav")):
        x, _ = sf.read(p, dtype="float32", stop=300 * SR)   # the first 5 minutes are plenty for one print each
        ref = [(t["start"], min(t["end"], 300.0), t["speaker"])
               for t in json.loads(p.with_suffix(".json").read_text())["turns"] if t["start"] < 300]
        for who in sorted({w for _, _, w in ref}):
            iv = exclusive_speech(ref, who, 0, len(x) / SR)
            if sum(e - s for s, e in iv) < 6:
                continue
            sp = speech_of(np.concatenate([x[int(s * SR):int(e * SR)] for s, e in iv])[:12 * SR])
            if sp is None:
                continue
            key = f"{p.stem}/{who}"
            out[key] = {"clean": voice.unit(win_vecs(sp).mean(axis=0)),
                        "revbab": voice.unit(win_vecs(augment(sp, "revbab", key)).mean(axis=0)),
                        "dem5": voice.unit(win_vecs(augment(sp, "dem5", key)).mean(axis=0))}
        print("cohort", p.stem, len(out), flush=True)
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    which = sys.argv[1:] or ["dev", "test", "cohort"]
    for s in which:
        if s == "cohort":
            f = OUT / "cohort.pkl"
            if not f.exists():
                pickle.dump(do_cohort(), open(f, "wb"))
            continue
        for sid in common.sets()[s]:
            f = OUT / f"{sid}.pkl"
            if f.exists():
                continue
            d = do_recording(sid)
            tmp = f.with_suffix(".tmp")
            pickle.dump(d, open(tmp, "wb"))
            tmp.rename(f)
            print(s, sid, "people", len(d["people"]), "found", {c: len(v["spk"]) for c, v in d["test"].items()},
                  flush=True)


if __name__ == "__main__":
    main()
