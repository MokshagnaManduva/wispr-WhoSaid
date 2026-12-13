"""Candidate systems: noise front-ends (A*) and segmenters/diarizers (B*).

A front-end maps 16 kHz audio -> 16 kHz audio (used for speaker separation only; the app keeps the original
audio for playback and speech-to-text). A segmenter maps audio -> list of (start, end, label); turns may
overlap (that is how overlapped speech is reported).
"""
from __future__ import annotations

from typing import Callable

import numpy as np

import common  # noqa: F401  (sets up the import path for the app)
from app import voice

FRONTENDS: dict[str, Callable[..., np.ndarray]] = {}
SEGMENTERS: dict[str, Callable[..., list]] = {}


def frontend(name):
    def deco(f):
        FRONTENDS[name] = f
        return f
    return deco


def segmenter(name):
    def deco(f):
        SEGMENTERS[name] = f
        return f
    return deco


@frontend("A0")
def a0(x: np.ndarray, **_) -> np.ndarray:
    return x


def _key(x: np.ndarray) -> str:
    import hashlib
    return hashlib.md5(x.tobytes()).hexdigest()


def _prints(x: np.ndarray, x_vad: np.ndarray | None = None) -> "voice.WindowPrints":
    """Speech regions + window voiceprints, cached on disk by audio content. With x_vad, speech is detected on
    x_vad (e.g. denoised audio) but voiceprints come from x (the original)."""
    key = _key(x) if x_vad is None else _key(x) + "_" + _key(x_vad)
    path = common.DATA / "cache" / "prints" / f"{key}.npz"
    if path.exists():
        z = np.load(path)
        regions = [tuple(r) for r in z["regions"].tolist()]
        wins = [(float(a), float(b), int(c)) for a, b, c in z["wins"].tolist()]
        return voice.WindowPrints(regions, wins, z["X"])
    if x_vad is None:
        wp = voice.window_prints(x)
    else:
        regions = voice.speech_regions(x_vad)
        wins = voice._windows(regions)
        X = np.stack([voice.embed(x[int(a * voice.SR):int(b * voice.SR)]) for a, b, _ in wins]) if wins \
            else np.zeros((0, 1))
        wp = voice.WindowPrints(regions, wins, X)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, regions=np.array(wp.regions).reshape(-1, 2), wins=np.array(wp.wins).reshape(-1, 3), X=wp.X)
    return wp


def _centered(wp: "voice.WindowPrints", center: float) -> "voice.WindowPrints":
    """Subtract a share of the recording's mean voiceprint (the room/mic 'colour' every window shares)."""
    if not center or len(wp.X) < 2:
        return wp
    Xc = wp.X - center * wp.X.mean(axis=0, keepdims=True)
    Xc /= np.linalg.norm(Xc, axis=1, keepdims=True) + 1e-9
    return voice.WindowPrints(wp.regions, wp.wins, Xc.astype(np.float32))


@segmenter("B0")
def b0(x: np.ndarray, cluster: float | None = None, center: float = 0.0, split2: float = 0.0,
       split_share: float = 0.15, fe_use: str = "all", _x0: np.ndarray | None = None, **_) -> list:
    """Current WhoSaid. Options: center = voiceprint mean-removal; split2 = if only one voice is found, raise the
    threshold step by step up to split2 and accept the first split where every voice has >= split_share of speech."""
    # fe_use: "all" = the front-end output is used for everything; "vad" = only for finding speech,
    # voiceprints from the original audio (_x0).
    if fe_use == "vad" and _x0 is not None and _x0 is not x:
        x, wp = _x0, _prints(_x0, x_vad=x)
    else:
        wp = _prints(x)
    wp = _centered(wp, center)
    wp = _drop_quiet_windows(x, wp, _.get("win_bg_db", 0.0))
    th = voice.config.CLUSTER_THRESHOLD if cluster is None else cluster
    noisy = bool(_.get("snr_cut")) and snr_estimate(x, wp.regions) < _["snr_cut"]
    if noisy:  # noisy room: voiceprints of one person spread out more, so merge more and drop tiny voices
        th = _.get("noisy_th", 0.30)
        _["bg_min_share"] = _.get("noisy_share", 0.05)
    d = voice._diarize_once(x, th, wp, False)
    if _.get("splitk") and len(d.centroids) >= 2:
        # Any count: one stricter step; accept if it adds a voice and every voice keeps >= split_share of speech.
        d2 = voice._diarize_once(x, _["splitk"], wp, False)
        tot = sum(d2.speech_seconds.values()) or 1
        if len(d2.centroids) > len(d.centroids) and min(d2.speech_seconds.values()) / tot >= split_share:
            d = d2
    if split2 and len(d.centroids) == 1:
        t = th
        while t + 0.05 <= split2 + 1e-9:
            t += 0.05
            d2 = voice._diarize_once(x, t, wp, False)
            tot = sum(d2.speech_seconds.values()) or 1
            if len(d2.centroids) >= 2 and min(d2.speech_seconds.values()) / tot >= split_share:
                d = d2
                break
    turns = [(t.start, t.end, t.cluster) for t in d.turns]
    return _drop_quiet_speakers(x, turns, _.get("spk_bg_db", 0.0), _.get("bg_min_share", 0.0))


def snr_estimate(x: np.ndarray, regions) -> float:
    """Rough signal-to-noise ratio (dB): loud end of speech frames vs the quiet floor of the recording."""
    fr = 400
    n = len(x) // fr
    if n < 20:
        return 99.0
    e = 10 * np.log10(np.mean(x[:n * fr].reshape(n, fr) ** 2, axis=1) + 1e-10)
    m = np.zeros(n, dtype=bool)
    for a, b in regions:
        m[int(a * voice.SR) // fr:int(b * voice.SR) // fr + 1] = True
    m = m[:n]
    if m.sum() < 10:
        return 99.0
    return float(np.percentile(e[m], 80) - np.percentile(e, 15))


def _db(x: np.ndarray, a: float, b: float) -> float:
    seg = x[int(a * voice.SR):int(b * voice.SR)]
    return float(10 * np.log10(np.mean(seg ** 2) + 1e-10)) if len(seg) else -100.0


def _drop_quiet_windows(x: np.ndarray, wp: "voice.WindowPrints", bg_db: float) -> "voice.WindowPrints":
    """Background talkers are quieter than the people at the phone: drop windows more than bg_db below the
    loud end (90th percentile) of this recording's speech windows, and speech regions left with no window."""
    if not bg_db or len(wp.wins) < 4:
        return wp
    lv = np.array([_db(x, a, b) for a, b, _ in wp.wins])
    keep = lv >= np.percentile(lv, 90) - bg_db
    wins = [w for w, k in zip(wp.wins, keep) if k]
    used = sorted({w[2] for w in wins})
    remap = {old: new for new, old in enumerate(used)}
    regions = [wp.regions[i] for i in used]
    wins = [(a, b, remap[r]) for a, b, r in wins]
    return voice.WindowPrints(regions, wins, wp.X[keep])


def _drop_quiet_speakers(x: np.ndarray, turns: list, bg_db: float, min_share: float = 0.0) -> list:
    """Drop whole speakers whose typical loudness is more than bg_db below the loudest speaker (background
    voices), and (optionally) speakers with less than min_share of all speech."""
    if not turns or (not bg_db and not min_share):
        return turns
    lv: dict = {}
    dur: dict = {}
    for a, b, c in turns:
        lv.setdefault(c, []).append((_db(x, a, b), b - a))
        dur[c] = dur.get(c, 0.0) + b - a
    med = {c: float(np.average([v for v, _ in vs], weights=[w for _, w in vs])) for c, vs in lv.items()}
    top = max(med.values())
    total = sum(dur.values())
    keep = {c for c in med if (not bg_db or med[c] >= top - bg_db) and dur[c] / total >= min_share}
    return [t for t in turns if t[2] in keep]


# ---------------- noise front-ends ----------------
MODELS = common.DATA / "models"
_denoisers: dict = {}


def _sherpa_denoise(x: np.ndarray, key: str, make_cfg) -> np.ndarray:
    import sherpa_onnx
    if key not in _denoisers:
        cfg = sherpa_onnx.OfflineSpeechDenoiserConfig(model=make_cfg(sherpa_onnx))
        _denoisers[key] = sherpa_onnx.OfflineSpeechDenoiser(cfg)
    d = _denoisers[key]
    out = []
    step = 30 * common.SR  # chunk long audio to keep memory flat
    for i in range(0, len(x), step):
        r = d.run(x[i:i + step], common.SR)
        y = np.asarray(r.samples, dtype=np.float32)
        if r.sample_rate != common.SR:
            from prepare import resample
            y = resample(y, r.sample_rate)
        out.append(y[:len(x[i:i + step])])
    y = np.concatenate(out)
    return np.pad(y, (0, max(0, len(x) - len(y))))[:len(x)]


def _mix(x: np.ndarray, y: np.ndarray, fe_mix: float) -> np.ndarray:
    """Blend a little of the original back in (fe_mix = share of original); this often helps voiceprints."""
    return (1 - fe_mix) * y + fe_mix * x if fe_mix else y


@frontend("A1")
def a1(x: np.ndarray, fe_mix: float = 0.0, **_) -> np.ndarray:
    """GTCRN (gtcrn_simple, MIT), via sherpa-onnx."""
    def cfg(s):
        return s.OfflineSpeechDenoiserModelConfig(
            gtcrn=s.OfflineSpeechDenoiserGtcrnModelConfig(model=str(MODELS / "gtcrn_simple.onnx")), num_threads=4)
    return _mix(x, _sherpa_denoise(x, "gtcrn", cfg), fe_mix)


def _dpdf(name: str):
    def f(x: np.ndarray, fe_mix: float = 0.0, fe_att: float = 0.0, **_) -> np.ndarray:
        def cfg(s):
            return s.OfflineSpeechDenoiserModelConfig(
                dpdfnet=s.OfflineSpeechDenoiserDpdfNetModelConfig(model=str(MODELS / f"{name}.onnx"),
                                                                  attenuation_limit_db=fe_att), num_threads=4)
        return _mix(x, _sherpa_denoise(x, f"{name}{fe_att}", cfg), fe_mix)
    return f


FRONTENDS["A2"] = _dpdf("dpdfnet2")          # DPDFNet-2 (Ceva), 16 kHz
FRONTENDS["A2b"] = _dpdf("dpdfnet_baseline")
FRONTENDS["A2-4"] = _dpdf("dpdfnet4")
FRONTENDS["A2-8"] = _dpdf("dpdfnet8")


# ---------------- overlap-aware segmenters ----------------
import overlap  # noqa: E402

def _seg(x: np.ndarray) -> "overlap.Seg":
    path = common.DATA / "cache" / "seg" / f"{_key(x)}.npz"
    if path.exists():
        z = np.load(path)
        return overlap.Seg(z["starts"], z["logp"], z["times"], z["p_ov"], z["p_sp"])
    sg = overlap.segment(x)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, starts=sg.starts, logp=sg.logp.astype(np.float32), times=sg.times, p_ov=sg.p_ov, p_sp=sg.p_sp)
    return sg


@segmenter("B1")
def b1(x: np.ndarray, cluster: float | None = None, ov_on: float = 0.5, ov_off: float | None = None,
       min_ov: float = 0.25, sec: str = "local", **_) -> list:
    """WhoSaid turns + seg-3.0 overlap detector adds the second speaker."""
    base = b0(x, cluster=cluster, **{k: v for k, v in _.items()
                                     if k in ("center", "split2", "split_share", "fe_use", "_x0", "win_bg_db", "spk_bg_db",
                                              "bg_min_share", "snr_cut", "noisy_th", "noisy_share")})
    xs = _.get("_x0") if _.get("seg_on", "orig") == "orig" and _.get("_x0") is not None else x
    return overlap.add_second_speaker(base, _seg(xs), on=ov_on, off=ov_off, min_ov=min_ov, sec=sec)


def _precomputed(tag: str):
    def f(x, **_):
        raise RuntimeError(f"{tag} runs in another venv: run cv_frontend.py --tag {tag} first")
    return f


for _t in ("A5f", "A5g", "A5m"):  # ClearerVoice FRCRN_SE_16K / MossFormerGAN_SE_16K / MossFormer2_SE_48K
    FRONTENDS[_t] = _precomputed(_t)


@frontend("A4")
def a4(x: np.ndarray, fe_mix: float = 0.0, **_) -> np.ndarray:
    """RNNoise (BSD) via pyrnnoise; it handles resampling to 48 kHz internally and expects int16 audio."""
    import pyrnnoise
    d = pyrnnoise.RNNoise(sample_rate=common.SR)
    pcm = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    out = [frame for _, frame in d.denoise_chunk(pcm, partial=True)]
    y = np.concatenate([np.asarray(f).reshape(-1) for f in out]).astype(np.float32) / 32767 if out else x
    return _mix(x, np.pad(y, (0, max(0, len(x) - len(y))))[:len(x)], fe_mix)


FRONTENDS["A3"] = _precomputed("A3")  # DeepFilterNet3, df_frontend.py


_sd: dict = {}


@segmenter("B2")
def b2(x: np.ndarray, sd_th: float = 0.5, on: float = 0.3, off: float = 0.5, **_) -> list:
    """sherpa-onnx pyannote pipeline: segmentation-3.0 (local speakers, overlap) + our ERes2NetV2 voiceprints +
    its fast clustering (sd_th = cosine-distance threshold)."""
    import sherpa_onnx
    key = (sd_th, on, off)
    if key not in _sd:
        cfg = sherpa_onnx.OfflineSpeakerDiarizationConfig(
            segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
                pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(
                    model=str(MODELS / "sherpa-onnx-pyannote-segmentation-3-0" / "model.onnx")), num_threads=4),
            embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                model=str(common.REPO / "backend" / "models" / "speaker_embedding.onnx"), num_threads=4),
            clustering=sherpa_onnx.FastClusteringConfig(num_clusters=-1, threshold=sd_th),
            min_duration_on=on, min_duration_off=off)
        _sd[key] = sherpa_onnx.OfflineSpeakerDiarization(cfg)
    res = _sd[key].process(x).sort_by_start_time()
    return [(s.start, s.end, s.speaker) for s in res]


def _external(name: str):
    """Systems that run in their own venv write cache/hyp/<name>/<frontend>/<cond>/<sample>.json:
    [[start, end, speaker], ...]."""
    def f(x, _sid=None, _cond="clean", _fe="A0", **_):
        import json
        p = common.DATA / "cache" / "hyp" / name / _fe / _cond / f"{_sid}.json"
        if not p.exists():
            raise RuntimeError(f"missing {p}: run the {name} runner first")
        return [tuple(t) for t in json.loads(p.read_text())]
    return f


for _n in ("B3", "B3x", "B4", "B5"):  # pyannote community-1 (+ exclusive) / DiariZen / Sortformer
    SEGMENTERS[_n] = _external(_n)


@segmenter("APP")
def app_pipeline(x: np.ndarray, **_) -> list:
    """Exactly what the app runs (backend/app/voice.py diarize with its config), overlaps included."""
    d = voice.diarize(x, prints=_prints(x), with_confidence=False)
    out = [(t.start, t.end, t.cluster) for t in d.turns]
    out += [(a, b, c) for t in d.turns for a, b, c in t.overlaps]
    return out
