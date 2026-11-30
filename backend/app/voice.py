"""Speaker separation and voice matching, fully offline (no API keys).

Pipeline:
  audio (16 kHz mono float32)
    -> Silero VAD: where is anyone speaking?
    -> 1.5 s sliding windows inside each speech region -> voiceprint per window
    -> agglomerative clustering of windows (cosine similarity) -> "who is the same voice?"
    -> tiny clusters (< MIN_SPEAKER_SECONDS of speech) never become new speakers
    -> windows stitched back into speaker turns (segments)
    -> each speaker's average voiceprint is compared with saved Person voiceprints

Models (bundled in backend/models, both run on CPU via sherpa-onnx / onnxruntime):
  - silero_vad.onnx                 voice activity detection (MIT)
  - speaker_embedding.onnx          3D-Speaker ERes2NetV2 voiceprint model (Apache-2.0)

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


@dataclass
class Diarization:
    turns: list[Turn]
    centroids: dict[int, np.ndarray]          # cluster -> unit voiceprint
    speech_seconds: dict[int, float]          # cluster -> total speech
    best_clip: dict[int, tuple[float, float]] = field(default_factory=dict)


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


def diarize(samples: np.ndarray, threshold: float | None = None, prints: WindowPrints | None = None,
            with_confidence: bool = True) -> Diarization:
    threshold = config.CLUSTER_THRESHOLD if threshold is None else threshold
    wp = prints or window_prints(samples)
    regions, wins, X = wp.regions, wp.wins, wp.X
    if not wins:
        return Diarization([], {}, {})
    labels = _cluster(X, threshold)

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
