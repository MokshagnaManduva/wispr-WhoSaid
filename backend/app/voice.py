"""Speaker separation and voice matching, fully offline (no API keys).

Pipeline:
  audio (16 kHz mono float32)
    -> Silero VAD: where is anyone speaking?
    -> 1.5 s sliding windows inside each speech region -> voiceprint per window
    -> agglomerative clustering of windows (cosine similarity) -> "who is the same voice?"
    -> tiny clusters (< MIN_SPEAKER_SECONDS of speech) never become new speakers
    -> windows stitched back into speaker turns (segments)
    -> room check: in noisy rooms merge more readily and drop tiny "voices" (background talkers);
       guarded splits when voices look blurred together (far-field, very similar voices)
    -> overlapped speech: pyannote segmentation-3.0 marks where a second person talks at the same time
    -> each speaker's average voiceprint is compared with saved Person voiceprints

Models (bundled in backend/models, all run on CPU via sherpa-onnx / onnxruntime):
  - silero_vad.onnx                 voice activity detection (MIT)
  - speaker_embedding.onnx          3D-Speaker ERes2NetV2 voiceprint model (Apache-2.0)
  - segmentation.onnx               pyannote segmentation-3.0, overlap detection (MIT; see overlap.py)

Model and thresholds were chosen by benchmarking on 20 real Hindi/Telugu recordings from
Indic DiarBench (see docs/benchmark.md).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field

import numpy as np
import sherpa_onnx

from . import config

SR = 16000
WIN = 1.5            # seconds per voiceprint window
HOP = 0.75           # window hop
MIN_WIN = 0.5        # regions shorter than this are too short to fingerprint
MERGE_GAP = 0.6      # join same-speaker pieces separated by less than this
MAX_SEGMENT = 25.0   # Sarvam's sync STT accepts up to 30 s per request


@dataclass
class Turn:
    start: float
    end: float
    cluster: int
    confidence: float = 1.0
    # Someone else talking at the same time inside this turn: (start, end, cluster).
    overlaps: list[tuple[float, float, int]] = field(default_factory=list)


@dataclass
class Diarization:
    turns: list[Turn]
    centroids: dict[int, np.ndarray]          # cluster -> unit voiceprint
    speech_seconds: dict[int, float]          # cluster -> total speech
    best_clip: dict[int, tuple[float, float]] = field(default_factory=dict)
    snr_db: float = 99.0                      # estimated signal-to-noise ratio of the recording
    noisy: bool = False
    # How the answer was reached, for the "How this was worked out" panel: counts and settings, no audio.
    info: dict = field(default_factory=dict)


_lock = threading.Lock()
_extractor: sherpa_onnx.SpeakerEmbeddingExtractor | None = None


def _get_extractor() -> sherpa_onnx.SpeakerEmbeddingExtractor:
    global _extractor
    with _lock:
        if _extractor is None:
            cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(
                model=str(config.MODELS_DIR / "speaker_embedding.onnx"), num_threads=config.VOICE_THREADS
            )
            _extractor = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)
        return _extractor


def dim() -> int:
    """Size of a voiceprint from the current model (voiceprints from another model are ignored)."""
    return _get_extractor().dim


def unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else v


def embed(samples: np.ndarray) -> np.ndarray:
    """Voiceprint (unit vector) for a chunk of 16 kHz audio."""
    ex = _get_extractor()
    with _lock:  # the extractor is not documented as thread-safe
        stream = ex.create_stream()
        stream.accept_waveform(SR, samples.astype(np.float32))
        stream.input_finished()
        return unit(np.array(ex.compute(stream), dtype=np.float32))


def enrolment_voiceprint(samples: np.ndarray) -> np.ndarray:
    """Voiceprint for a registration clip: average of windows over the speech only."""
    regions = speech_regions(samples)
    speech = np.concatenate([samples[int(s * SR):int(e * SR)] for s, e in regions]) if regions else samples
    if len(speech) < SR * 2:
        raise ValueError("Need at least 2 seconds of clear speech to register a voice.")
    vecs = [embed(speech[i:i + int(3 * SR)]) for i in range(0, max(1, len(speech) - SR), int(1.5 * SR))]
    vecs = [v for v in vecs if v.size]
    return unit(np.mean(vecs, axis=0))


def speech_regions(samples: np.ndarray) -> list[tuple[float, float]]:
    cfg = sherpa_onnx.VadModelConfig()
    cfg.silero_vad.model = str(config.MODELS_DIR / "silero_vad.onnx")
    cfg.silero_vad.threshold = 0.5
    cfg.silero_vad.min_silence_duration = 0.3
    cfg.silero_vad.min_speech_duration = 0.25
    cfg.silero_vad.max_speech_duration = 30
    cfg.sample_rate = SR
    vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=60)
    win = cfg.silero_vad.window_size
    out: list[tuple[float, float]] = []

    def drain():
        while not vad.empty():
            seg = vad.front
            start = seg.start / SR
            out.append((start, start + len(seg.samples) / SR))
            vad.pop()

    for i in range(0, len(samples), win):
        vad.accept_waveform(samples[i:i + win])
        drain()
    vad.flush()
    drain()
    return out


def _windows(regions: list[tuple[float, float]]) -> list[tuple[float, float, int]]:
    """(start, end, region_index) windows covering each speech region."""
    wins = []
    for ri, (s, e) in enumerate(regions):
        length = e - s
        if length < MIN_WIN:
            continue
        if length <= WIN:
            wins.append((s, e, ri))
            continue
        t = s
        while t + WIN < e:
            wins.append((t, t + WIN, ri))
            t += HOP
        wins.append((e - WIN, e, ri))
    return wins


def _cluster(X: np.ndarray, threshold: float) -> np.ndarray:
    """Average-linkage agglomerative clustering on cosine similarity."""
    n = len(X)
    labels = np.arange(n)
    if n <= 1:
        return labels
    sims = X @ X.T
    np.fill_diagonal(sims, -np.inf)
    sizes = np.ones(n)
    active = np.ones(n, dtype=bool)
    while True:
        i, j = np.unravel_index(np.argmax(sims), sims.shape)
        if sims[i, j] < threshold:
            break
        # merge j into i; average linkage = size-weighted mean of similarities
        new_row = (sims[i] * sizes[i] + sims[j] * sizes[j]) / (sizes[i] + sizes[j])
        sizes[i] += sizes[j]
        sims[i, :] = new_row
        sims[:, i] = new_row
        sims[i, i] = -np.inf
        sims[j, :] = -np.inf
        sims[:, j] = -np.inf
        active[j] = False
        labels[labels == j] = i
    _, labels = np.unique(labels, return_inverse=True)
    return labels


@dataclass
class WindowPrints:
    regions: list[tuple[float, float]]
    wins: list[tuple[float, float, int]]
    X: np.ndarray  # one unit voiceprint per window


def window_prints(samples: np.ndarray) -> WindowPrints:
    """The expensive part: speech detection + a voiceprint for every window."""
    regions = speech_regions(samples)
    wins = _windows(regions)
    X = np.stack([embed(samples[int(s * SR):int(e * SR)]) for s, e, _ in wins]) if wins else np.zeros((0, 1))
    return WindowPrints(regions, wins, X)


def snr_estimate(samples: np.ndarray, regions: list[tuple[float, float]]) -> float:
    """Rough signal-to-noise ratio (dB): the loud end of speech frames vs the quiet floor of the recording."""
    fr = 400
    n = len(samples) // fr
    if n < 20:
        return 99.0
    e = 10 * np.log10(np.mean(samples[:n * fr].reshape(n, fr) ** 2, axis=1) + 1e-10)
    m = np.zeros(n, dtype=bool)
    for a, b in regions:
        m[int(a * SR) // fr:int(b * SR) // fr + 1] = True
    m = m[:n]
    if m.sum() < 10:
        return 99.0
    return float(np.percentile(e[m], 80) - np.percentile(e, 15))


def diarize(samples: np.ndarray, threshold: float | None = None, prints: WindowPrints | None = None,
            with_confidence: bool = True, overlaps: bool = True) -> Diarization:
    """Who spoke when. Adapts to the room (noisy rooms cluster differently), splits a single found voice into two
    when that is clearly better, and marks overlapped speech. Settings were tuned on Indic DiarBench with added
    noise and room echo (scripts/bench, docs/benchmark.md)."""
    wp = prints or window_prints(samples)
    snr = snr_estimate(samples, wp.regions)
    noisy = snr < config.NOISY_SNR_DB
    # Noisy rooms group the windows with a capped Ward rule (see _cluster_ward_cap); its "threshold" is a merge
    # cost, where smaller is stricter. Quiet rooms, and callers that pass a threshold, use average linkage.
    ward = noisy and threshold is None and config.NOISY_WARD_CUT > 0
    if threshold is None:
        threshold = config.NOISY_WARD_CUT if ward else (config.NOISY_CLUSTER_THRESHOLD if noisy else config.CLUSTER_THRESHOLD)
    d = _diarize_once(samples, threshold, wp, with_confidence, ward)
    info = {"speech_regions": len(wp.regions), "speech_seconds": round(sum(e - s for s, e in wp.regions), 1),
            "windows": len(wp.wins), "window_seconds": WIN, "method": "ward" if ward else "average",
            "threshold": round(threshold, 3), "used_threshold": round(threshold, 3), "runs": 1, "split": None,
            "first_voices": len(d.centroids), "dropped_background": 0, "overlap": "off", "overlap_moments": 0}

    # Only one voice found? Try stricter settings; accept the first real two-voice split.
    t, steps = threshold, 0
    while len(d.centroids) == 1 and (steps < 4 if ward else t + 0.05 <= config.SPLIT_UP_TO + 1e-9):
        steps += 1
        t = t * 0.85 if ward else t + 0.05
        d2 = _diarize_once(samples, t, wp, with_confidence, ward)
        info["runs"] += 1
        total = sum(d2.speech_seconds.values()) or 1.0
        smallest = min(d2.speech_seconds.values()) if d2.centroids else 0.0
        # A short second voice is believed only while the setting is still mild (see SPLIT_SURE_UP_TO): at the
        # strict end one person's own turns start to fall apart, a few seconds at a time.
        long_enough = smallest >= config.SPLIT_MIN_SECONDS or (not ward and t <= config.SPLIT_SURE_UP_TO + 1e-9)
        if len(d2.centroids) >= 2 and smallest / total >= config.SPLIT_MIN_SHARE and long_enough:
            d = d2
            info.update(split="one_to_two", used_threshold=round(t, 3))

    # Two or more voices: one stricter step, kept only if it adds a voice and every voice still has a real share
    # of the speech. Never changed a real benchmark recording; it separates very similar voices (e.g. two
    # synthetic voices in the clinic demo).
    if len(d.centroids) >= 2 and not ward:
        d2 = _diarize_once(samples, config.CLUSTER_THRESHOLD + 0.05, wp, with_confidence)
        info["runs"] += 1
        total = sum(d2.speech_seconds.values()) or 1.0
        if len(d2.centroids) > len(d.centroids) and min(d2.speech_seconds.values()) / total >= config.SPLIT_MIN_SHARE:
            d = d2
            info.update(split="extra_voice", used_threshold=round(config.CLUSTER_THRESHOLD + 0.05, 3))

    if noisy and len(d.centroids) > 1:
        # In a noisy room, "voices" with a sliver of the speech are almost always background talkers.
        total = sum(d.speech_seconds.values()) or 1.0
        drop = {c for c, sec in d.speech_seconds.items() if sec / total < config.NOISY_MIN_SHARE}
        if drop and len(drop) < len(d.centroids):
            info["dropped_background"] = len(drop)
            d = Diarization([t for t in d.turns if t.cluster not in drop],
                            {c: v for c, v in d.centroids.items() if c not in drop},
                            {c: v for c, v in d.speech_seconds.items() if c not in drop},
                            {c: v for c, v in d.best_clip.items() if c not in drop})
    d.snr_db, d.noisy = round(snr, 1), noisy
    d.info = info
    if noisy:
        info["overlap"] = "off_noisy"
    elif len(d.centroids) < 2:
        info["overlap"] = "one_voice"

    if overlaps and not noisy and len(d.centroids) > 1:
        from . import overlap
        if overlap.available():
            info["overlap"] = "on"
            base = [(t.start, t.end, t.cluster) for t in d.turns]
            for a, b, c in overlap.second_speakers(samples, base):
                mid = (a + b) / 2
                host = min(d.turns, key=lambda t: 0.0 if t.start <= mid < t.end else min(abs(t.start - mid),
                                                                                         abs(t.end - mid)))
                if host.cluster != c and host.start - 0.5 <= mid <= host.end + 0.5:
                    host.overlaps.append((a, b, c))
                    info["overlap_moments"] += 1
    return d


def _cluster_ward_cap(X: np.ndarray, cut: float, cap: float) -> np.ndarray:
    """Ward-style grouping whose size term stops growing at `cap` windows per cluster.
    Merge cost = sqrt(2*mi*mj/(mi+mj)) * |mean_i - mean_j| with m = min(size, cap): small clusters merge readily,
    which pulls a person's noise-scattered windows together; big clusters are compared by the distance between
    their mean voiceprints only, so two real people stay apart and the cut does not drift with recording length.
    Stops when the cheapest merge costs >= cut. Used in noisy rooms (babble and hall: wrong names roughly
    halved against average linkage on the held-out test set, 11 Dec 2026)."""
    n = len(X)
    labels = np.arange(n)
    if n <= 1:
        return labels
    S = X.astype(np.float64).copy()
    cnt = np.ones(n)
    G = S @ S.T
    sq = np.diag(G)
    D = np.sqrt(np.maximum(sq[:, None] + sq[None, :] - 2 * G, 0.0))
    np.fill_diagonal(D, np.inf)
    active = np.ones(n, dtype=bool)
    while True:
        i, j = np.unravel_index(np.argmin(D), D.shape)
        if not D[i, j] < cut:
            break
        S[i] += S[j]
        cnt[i] += cnt[j]
        active[j] = False
        D[j, :] = np.inf
        D[:, j] = np.inf
        dist = np.linalg.norm(S / cnt[:, None] - S[i] / cnt[i], axis=1)
        m = np.minimum(cnt, cap)
        row = np.sqrt(2 * m[i] * m / (m[i] + m)) * dist
        row[~active] = np.inf
        row[i] = np.inf
        D[i, :] = row
        D[:, i] = row
        labels[labels == j] = i
    return np.unique(labels, return_inverse=True)[1]


def _diarize_once(samples: np.ndarray, threshold: float, wp: WindowPrints, with_confidence: bool,
                  ward: bool = False) -> Diarization:
    regions, wins, X = wp.regions, wp.wins, wp.X
    if not wins:
        return Diarization([], {}, {})
    labels = _cluster_ward_cap(X, threshold, config.NOISY_WARD_CAP) if ward else _cluster(X, threshold)

    # Clusters with too little speech never become a speaker of their own
    # (under MIN_SPEAKER_SECONDS, or under 3% of all speech). Then refine: every
    # window moves to its nearest speaker centre, twice (k-means style).
    dur: dict[int, float] = {}
    for (s, e, _), c in zip(wins, labels):
        dur[c] = dur.get(c, 0.0) + min(e - s, HOP)
    limit = max(config.MIN_SPEAKER_SECONDS, 0.03 * sum(dur.values()))
    big = [c for c, d in dur.items() if d >= limit] or [max(dur, key=dur.get)]
    for _ in range(3):
        cents = {c: unit(X[labels == c].mean(axis=0)) for c in big if (labels == c).any()}
        big = list(cents)
        C = np.stack([cents[c] for c in big])
        labels = np.array(big)[np.argmax(X @ C.T, axis=1)]

    # Smooth single-window label flips inside a region (A B A -> A A A).
    for k in range(1, len(wins) - 1):
        if wins[k - 1][2] == wins[k][2] == wins[k + 1][2] and labels[k - 1] == labels[k + 1] != labels[k]:
            labels[k] = labels[k - 1]

    remap = {c: i for i, c in enumerate(sorted(set(labels.tolist()), key=lambda c: np.where(labels == c)[0][0]))}
    labels = np.array([remap[c] for c in labels])
    centroids = {c: unit(X[labels == c].mean(axis=0)) for c in remap.values()}

    # Stitch windows into turns: inside a region, boundaries sit halfway between
    # the centres of neighbouring windows with different labels.
    pieces: list[Turn] = []
    for ri, (rs, re_) in enumerate(regions):
        idx = [k for k, w in enumerate(wins) if w[2] == ri]
        if not idx:
            # Too short to fingerprint ("haan", "okay"): give it to the nearest speaker in time.
            mid = (rs + re_) / 2
            k = min(range(len(wins)), key=lambda k: abs((wins[k][0] + wins[k][1]) / 2 - mid))
            if abs((wins[k][0] + wins[k][1]) / 2 - mid) < 3.0:
                pieces.append(Turn(rs, re_, int(labels[k])))
            continue
        cur_start, cur_label = rs, labels[idx[0]]
        for a, b in zip(idx, idx[1:]):
            if labels[b] != cur_label:
                ca = (wins[a][0] + wins[a][1]) / 2
                cb = (wins[b][0] + wins[b][1]) / 2
                cut = (ca + cb) / 2
                pieces.append(Turn(cur_start, cut, int(cur_label)))
                cur_start, cur_label = cut, labels[b]
        pieces.append(Turn(cur_start, re_, int(cur_label)))

    turns: list[Turn] = []
    for p in pieces:
        if turns and turns[-1].cluster == p.cluster and p.start - turns[-1].end < MERGE_GAP \
                and p.end - turns[-1].start <= MAX_SEGMENT:
            turns[-1].end = p.end
        else:
            turns.append(p)
    # Hard-split anything still too long for one STT request.
    final: list[Turn] = []
    for t in turns:
        s = t.start
        while t.end - s > MAX_SEGMENT:
            final.append(Turn(s, s + MAX_SEGMENT, t.cluster))
            s += MAX_SEGMENT
        final.append(Turn(s, t.end, t.cluster))

    # Per-turn confidence = similarity of the turn's voiceprint to its speaker centroid. The turn's voiceprint
    # is the mean of the window voiceprints inside it (already computed), so no new model run on long audio:
    # embedding a whole 30 s turn needed ~450 MB, too much for a 512 MB server.
    centres = np.array([(w[0] + w[1]) / 2 for w in wins])
    speech = {c: 0.0 for c in centroids}
    best: dict[int, tuple[float, float, float]] = {}
    for t in final:
        if with_confidence:
            inside = (centres >= t.start) & (centres < t.end)
            if inside.any():
                t.confidence = round(float(unit(X[inside].mean(axis=0)) @ centroids[t.cluster]), 3)
            elif t.end - t.start >= MIN_WIN:
                seg = samples[int(t.start * SR):int(min(t.end, t.start + 3.0) * SR)]
                t.confidence = round(float(embed(seg) @ centroids[t.cluster]), 3)
        speech[t.cluster] += t.end - t.start
        # Best clip for "who is this?": confident turn, ideally 3-8 s long.
        length = t.end - t.start
        score = t.confidence - abs(min(length, 8) - 5) * 0.03
        if length >= 1.5 and (t.cluster not in best or score > best[t.cluster][2]):
            best[t.cluster] = (t.start, min(t.end, t.start + 6.0), score)
    clips = {c: (b[0], b[1]) for c, b in best.items()}
    for c in centroids:
        if c not in clips:
            t = max((t for t in final if t.cluster == c), key=lambda t: t.end - t.start)
            clips[c] = (t.start, t.end)
    return Diarization(final, centroids, speech, clips)


@dataclass
class Match:
    person_id: int | None
    score: float
    status: str  # known | maybe | unknown


def match_speakers(centroids: dict[int, np.ndarray],
                   people: list[tuple[int, list[np.ndarray]]]) -> dict[int, Match]:
    """Assign each speaker cluster to at most one saved person.

    Above AUTO_MATCH -> known, between MAYBE_MATCH and AUTO_MATCH -> maybe ("Priya?"),
    below -> unknown. A person is never given to two speakers: highest scores win.
    """
    pairs = []
    for c, v in centroids.items():
        for pid, prints in people:
            if prints:
                pairs.append((max(float(v @ p) for p in prints), c, pid))
    pairs.sort(reverse=True)
    result = {c: Match(None, 0.0, "unknown") for c in centroids}
    used_people, used_clusters = set(), set()
    for score, c, pid in pairs:
        if c in used_clusters or pid in used_people or score < config.MAYBE_MATCH:
            continue
        status = "known" if score >= config.AUTO_MATCH else "maybe"
        result[c] = Match(pid, round(score, 3), status)
        used_clusters.add(c)
        used_people.add(pid)
    for c in centroids:  # keep best score for display even when unknown
        if result[c].person_id is None:
            scores = [s for s, cc, _ in pairs if cc == c]
            result[c].score = round(max(scores), 3) if scores else 0.0
    return result
