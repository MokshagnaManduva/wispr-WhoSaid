"""Make noisy copies of the benchmark audio (fixed seed, so every system hears exactly the same noise).

Conditions:
  noise10 / noise5 / noise0   DEMAND background noise (cafeteria, restaurant, hallway, traffic, kitchen; CC BY 4.0)
                              at 10 / 5 / 0 dB SNR
  babble5                     5-7 other DiarBench talkers mixed together at 5 dB SNR ("crowded room")
  hall                        the finale scenario: room echo (RT60 ~0.7 s, phone 1.5-2.5 m from talkers)
                              plus babble at 10 dB SNR and hallway noise at 15 dB

SNR is measured against the level of reference speech only (silence doesn't count).

DEMAND: download <ENV>_16k.zip for PCAFETER PRESTO OHALLWAY STRAFFIC DKITCHEN from
https://zenodo.org/records/1227121 and unzip into $BENCH_DATA/demand/.
"""
from __future__ import annotations

import argparse
import zlib

import numpy as np
import soundfile as sf

import common

DEMAND_ENVS = ["PCAFETER", "PRESTO", "OHALLWAY", "STRAFFIC", "DKITCHEN"]


def speech_rms(x: np.ndarray, ref: list) -> float:
    mask = np.zeros(len(x), dtype=bool)
    for s, e, _ in ref:
        mask[int(s * common.SR):int(e * common.SR)] = True
    seg = x[mask] if mask.any() else x
    return float(np.sqrt(np.mean(seg ** 2)) + 1e-9)


def fit(noise: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    if len(noise) < n:
        noise = np.tile(noise, n // len(noise) + 1)
    start = rng.integers(0, len(noise) - n + 1)
    return noise[start:start + n]


def at_snr(noise: np.ndarray, target_rms: float, snr_db: float) -> np.ndarray:
    rms = float(np.sqrt(np.mean(noise ** 2)) + 1e-9)
    return noise * (target_rms / rms) / (10 ** (snr_db / 20))


def demand(env: str) -> np.ndarray:
    x, sr = sf.read(common.DATA / "demand" / env / "ch01.wav", dtype="float32")
    assert sr == common.SR
    return x


def babble(n: int, rng: np.random.Generator) -> np.ndarray:
    pool = sorted((common.DATA / "pool").glob("*.wav"))
    k = int(rng.integers(5, 8))
    out = np.zeros(n, dtype=np.float32)
    for p in rng.choice(pool, size=k, replace=False):
        y, _ = sf.read(p, dtype="float32")
        y = fit(y, n, rng)
        out += y / (np.sqrt(np.mean(y ** 2)) + 1e-9)
    return out


def reverb(x: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    import pyroomacoustics as pra
    room_dim = [8.0, 6.0, 3.0]
    e_abs, max_order = pra.inverse_sabine(0.7, room_dim)
    room = pra.ShoeBox(room_dim, fs=common.SR, materials=pra.Material(e_abs), max_order=min(max_order, 17))
    mic = np.array([4.0, 3.0, 0.8])
    ang = rng.uniform(0, 2 * np.pi)
    dist = rng.uniform(1.5, 2.5)
    src = np.clip(mic + [dist * np.cos(ang), dist * np.sin(ang), 0.4], 0.3, [7.7, 5.7, 2.7])
    room.add_source(src.tolist(), signal=x)
    room.add_microphone(mic.tolist())
    room.simulate()
    y = room.mic_array.signals[0][:len(x)].astype(np.float32)
    return y * (np.sqrt(np.mean(x ** 2)) / (np.sqrt(np.mean(y ** 2)) + 1e-9))


def make(cond: str, sid: str) -> np.ndarray:
    rng = np.random.default_rng(zlib.crc32(f"{cond}/{sid}".encode()))
    x = common.load_audio(sid)
    ref = common.load_ref(sid)
    level = speech_rms(x, ref)
    n = len(x)
    if cond.startswith("noise"):
        snr = float(cond[5:])
        y = x + at_snr(fit(demand(DEMAND_ENVS[int(rng.integers(len(DEMAND_ENVS)))]), n, rng), level, snr)
    elif cond.startswith("babble"):
        y = x + at_snr(babble(n, rng), level, float(cond[6:]))
    elif cond == "hall":
        # One reverberant room for the whole recording (a single-source approximation: all talkers share a path).
        xr = reverb(x, rng)
        y = xr + at_snr(babble(n, rng), level, 10) + at_snr(fit(demand("OHALLWAY"), n, rng), level, 15)
    else:
        raise ValueError(cond)
    peak = float(np.max(np.abs(y)))
    return (y / peak * 0.95 if peak > 0.99 else y).astype(np.float32)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cond", default="noise10,noise5,noise0,babble5,hall")
    ap.add_argument("--set", default="dev,test")
    a = ap.parse_args()
    ids = [i for s in a.set.split(",") for i in common.sets()[s]]
    for cond in a.cond.split(","):
        out = common.DATA / "noisy" / cond
        out.mkdir(parents=True, exist_ok=True)
        for sid in ids:
            if not (out / f"{sid}.wav").exists():
                sf.write(out / f"{sid}.wav", make(cond, sid), common.SR)
        print(cond, "done", flush=True)


if __name__ == "__main__":
    main()
