"""Experiment: what should the microphone capture and the audio front-end do?

Applies a capture-style front-end (WebRTC noise suppression / gain control as a stand-in for Chrome, WPE
dereverberation, high-pass, pre-emphasis, loudness normalisation) to benchmark audio, then runs the app's own
pipeline (voice.diarize) and scores it. One JSON line per (front-end, use, condition, recording) is appended to
$BENCH_DATA/cache/exp_capture/<set>.jsonl; exp_capture_report.py turns that into tables.

  python exp_capture.py --fe none,ns1,ns2,ns3,ns4,agc,ns2agc,ns4agc --cond clean,noise10,noise5,noise0,babble5,hall
  python exp_capture.py --fe hp120 --use vad,emb --cond clean,hall
  python exp_capture.py --set test --fe none,ns4 --cond clean,hall

use: all = processed audio for everything; vad = processed audio only to find speech, voiceprints from the
original; emb = speech found on the original, voiceprints from the processed audio; snr0 = processed audio for
speech and voiceprints, but the app's room check (SNR estimate, overlap pass) sees the original.
A "q20:" prefix first makes the recording 20 dB quieter (and 16-bit, like the app's WAV), e.g. q20:agc.
"""
from __future__ import annotations

import argparse
import json
import os
import time

os.environ.setdefault("VOICE_THREADS", "1")

import numpy as np
from scipy import signal

import common
import systems
from app import voice
from score import score

SR = common.SR
OUT = common.DATA / "cache" / "exp_capture"


def app_tag() -> str:
    """The app's pipeline changes while experiments run (other work in progress): results are kept per version of
    backend/app/{voice,config,overlap}.py so numbers from different pipelines are never mixed."""
    import hashlib
    h = hashlib.md5()
    for f in ("voice.py", "config.py", "overlap.py"):
        h.update((common.REPO / "backend" / "app" / f).read_bytes())
    return h.hexdigest()[:8]


TAG = app_tag()  # read at import, i.e. the code this process actually runs


# ---------------- front-ends ----------------
def webrtc(x: np.ndarray, ns: int = 0, agc: int = 0) -> np.ndarray:
    """webrtc-noise-gain 1.2.4 (webrtc-audio-processing 1.x): ns 0-4 (off, low, moderate, high, very high),
    agc = target level in dBFS below full scale (0 = off; WebRTC's default target is 3). 10 ms frames, int16."""
    from webrtc_noise_gain import AudioProcessor
    ap = AudioProcessor(agc, ns)
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    n = len(pcm) // 160
    out = np.empty(n * 160, dtype=np.int16)
    for i in range(n):
        r = ap.Process10ms(pcm[i * 160:(i + 1) * 160].tobytes())
        out[i * 160:(i + 1) * 160] = np.frombuffer(r.audio, dtype=np.int16)
    y = out.astype(np.float32) / 32767
    return np.pad(y, (0, len(x) - len(y)))


def wpe(x: np.ndarray, taps: int = 10, delay: int = 3, iters: int = 3) -> np.ndarray:
    """Single-channel WPE dereverberation (nara_wpe), STFT 512/128."""
    from nara_wpe.utils import istft, stft
    from nara_wpe.wpe import wpe as _wpe
    Y = stft(x[None, :].astype(np.float64), size=512, shift=128).transpose(2, 0, 1)  # (F, D, T)
    Z = _wpe(Y, taps=taps, delay=delay, iterations=iters, statistics_mode="full")
    y = istft(Z.transpose(1, 2, 0), size=512, shift=128)[0]
    y = np.pad(y, (0, max(0, len(x) - len(y))))[:len(x)]
    return y.astype(np.float32)


def highpass(x: np.ndarray, hz: float) -> np.ndarray:
    sos = signal.butter(2, hz, "highpass", fs=SR, output="sos")
    return signal.sosfilt(sos, x).astype(np.float32)


def preemph(x: np.ndarray, a: float = 0.97) -> np.ndarray:
    y = np.append(x[0], x[1:] - a * x[:-1]).astype(np.float32)
    return y / max(1.0, float(np.abs(y).max()))


def loudnorm(x: np.ndarray, target_db: float = -20.0) -> np.ndarray:
    """One gain for the whole recording: RMS of the loud half of 25 ms frames to target_db, never clipping."""
    fr = 400
    n = len(x) // fr
    e = np.sqrt(np.mean(x[:n * fr].reshape(n, fr) ** 2, axis=1) + 1e-12)
    lvl = 20 * np.log10(np.sqrt(np.mean(e[e >= np.median(e)] ** 2)))
    g = 10 ** ((target_db - lvl) / 20)
    g = min(g, 0.99 / (float(np.abs(x).max()) + 1e-9))
    return (x * g).astype(np.float32)


FE = {
    "none": lambda x: x,
    "ns1": lambda x: webrtc(x, ns=1), "ns2": lambda x: webrtc(x, ns=2),
    "ns3": lambda x: webrtc(x, ns=3), "ns4": lambda x: webrtc(x, ns=4),
    "agc": lambda x: webrtc(x, agc=3),
    "ns2agc": lambda x: webrtc(x, ns=2, agc=3), "ns3agc": lambda x: webrtc(x, ns=3, agc=3),
    "ns4agc": lambda x: webrtc(x, ns=4, agc=3),
    "ns0": lambda x: webrtc(x),  # WebRTC with NS and AGC off: only its built-in high-pass remains
    "wpe": wpe, "wpe30": lambda x: wpe(x, taps=30),
    "hp80": lambda x: highpass(x, 80), "hp120": lambda x: highpass(x, 120), "hp200": lambda x: highpass(x, 200),
    "preemph": preemph,
    "loudnorm": loudnorm,
}


def quiet(x: np.ndarray, db: float) -> np.ndarray:
    """Phone far from the talkers: db quieter, stored as 16-bit like the app's WAV."""
    return (np.round(x * 10 ** (-db / 20) * 32767) / 32767).astype(np.float32)


def base_audio(sid: str, cond: str, fe: str) -> np.ndarray:
    x = common.load_audio(sid, cond)
    if fe.startswith("q"):
        x = quiet(x, float(fe.split(":")[0][1:]))
    return x


def fe_audio(sid: str, cond: str, fe: str) -> tuple[np.ndarray, float]:
    """(processed audio, seconds it took or 0 if cached)."""
    x = base_audio(sid, cond, fe)
    name = fe.split(":")[-1]
    if name == "none":
        return x, 0.0
    path = common.DATA / "cache" / "fe" / ("CAP_" + fe.replace(":", "_")) / cond / f"{sid}.npy"
    if path.exists():
        return np.load(path), 0.0
    t0 = time.perf_counter()
    y = FE[name](x).astype(np.float32)
    dt = time.perf_counter() - t0
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, y)
    return y, dt


def app_turns(x: np.ndarray, wp) -> tuple[list, "voice.Diarization"]:
    d = voice.diarize(x, prints=wp, with_confidence=False)
    out = [(t.start, t.end, t.cluster) for t in d.turns]
    out += [(a, b, c) for t in d.turns for a, b, c in t.overlaps]
    return out, d


def run_one(sid: str, cond: str, fe: str, use: str) -> dict:
    x0 = base_audio(sid, cond, fe)
    y, fe_s = fe_audio(sid, cond, fe)
    t0 = time.perf_counter()
    if use == "all" or fe.split(":")[-1] == "none":
        hyp, d = app_turns(y, systems._prints(y))
    elif use == "vad":   # speech found on processed audio, voiceprints (and everything else) from the original
        hyp, d = app_turns(x0, systems._prints(x0, x_vad=y))
    elif use == "emb":   # speech found on the original, voiceprints from processed audio
        hyp, d = app_turns(x0, systems._prints(y, x_vad=x0))
    elif use == "snr0":  # processed audio for speech + voiceprints, but the room check (SNR) sees the original
        hyp, d = app_turns(x0, systems._prints(y))
    else:
        raise ValueError(use)
    seg_s = time.perf_counter() - t0
    meta = common.load_meta(sid)
    s = score(common.load_ref(sid), hyp, meta["duration"])
    return {"fe": fe, "use": use, "cond": cond, "sid": sid, "dur": meta["duration"], "ref": s.ref_speech,
            "miss": s.miss, "fa": s.fa, "conf": s.conf, "conf1": s.conf1, "n_ref": s.n_ref, "n_hyp": s.n_hyp,
            "snr": d.snr_db, "noisy": bool(d.noisy), "fe_s": fe_s, "seg_s": seg_s}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="dev")
    ap.add_argument("--fe", default="none")
    ap.add_argument("--use", default="all")
    ap.add_argument("--cond", default="clean")
    a = ap.parse_args()
    ids = common.sets()[a.set]
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"{a.set}-{TAG}.jsonl"
    done = set()
    if out.exists():
        for line in out.read_text().splitlines():
            r = json.loads(line)
            done.add((r["fe"], r["use"], r["cond"], r["sid"]))
    for fe in a.fe.split(","):
        for use in a.use.split(","):
            for cond in a.cond.split(","):
                rows = []
                for sid in ids:
                    if (fe, use, cond, sid) in done:
                        continue
                    r = run_one(sid, cond, fe, use)
                    rows.append(r)
                    with out.open("a") as f:
                        f.write(json.dumps(r) + "\n")
                if rows:
                    ref = sum(r["ref"] for r in rows)
                    print(f"{fe:10s} {use:4s} {cond:8s} wrong {100*sum(r['conf1'] for r in rows)/ref:5.1f}  "
                          f"DER {100*sum(r['miss']+r['fa']+r['conf'] for r in rows)/ref:5.1f}  "
                          f"count±1 {np.mean([abs(r['n_hyp']-r['n_ref'])<=1 for r in rows]):.2f}  n {len(rows)}",
                          flush=True)


if __name__ == "__main__":
    main()
