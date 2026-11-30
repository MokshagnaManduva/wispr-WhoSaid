# How well does WhoSaid tell people apart? (benchmark, 27 Nov 2026)

**Data:** 20 real recordings from [Indic DiarBench](https://huggingface.co/datasets/sarvamai/indic-diarbench)
(Sarvam AI + AI4Bharat, CC BY 4.0): 10 Hindi + 10 Telugu, 41 minutes, 2-8 speakers, near-field meetings,
far-field and in-the-wild audio. Human-labelled speaker turns. 20.5% of reference speech is overlapped
(up to 35% in Telugu meetings).

**Scoring:** frame-level diarization error rate (DER), no collar, overlap counted, the same convention as the
Anuvani-Diarization paper (arXiv 2610.20327). Split into *miss* (speech nobody was assigned to),
*confusion* (speech given to the wrong person) and speaker-count accuracy. For WhoSaid, **confusion is the
number that matters**: it is "the wrong name on a line".

## 1. Voiceprint model (same pipeline, best clustering setting for each)

| Voiceprint model (via sherpa-onnx) | Confusion | Speakers counted within ±1 | Registered-voice EER | Speed (s per s of audio, 4 CPU threads) |
|---|---|---|---|---|
| **3D-Speaker ERes2NetV2** (chosen) | **5.5-8.7%** | 75-80% | **8.7%** | 0.034 |
| NVIDIA TitaNet-Small | 6.0% | 70% | 10.9% | 0.008 |
| NVIDIA TitaNet-Large | 6.3% | 70% | 15.4% | – |
| 3D-Speaker CAM++ (zh-en advanced) | 6.3% | 70% | 22.8% | 0.009 |
| 3D-Speaker ERes2Net base (first version) | 7.8% | 75% | 25.7% | 0.017 |
| WeSpeaker ResNet34-LM | 20.8% | 45% | – | – |

Registered-voice EER: each speaker was enrolled from 4-20 s of their own non-overlapped speech in one half
of a recording, then matched against the speakers WhoSaid found in the other half.

## 2. Clustering

| Setting | Full recordings: confusion / count ±1 | First 30 s only: confusion / count ±1 |
|---|---|---|
| First version (threshold 0.50) | 46.4% / 0% | – |
| **Threshold 0.40 + reassignment (chosen)** | **8.7% / 80%** | **9.1% / 75%** |
| Spectral clustering (eigengap) | 5.5% / 75% | 36.8% / 40% |

Spectral clustering is slightly better on long meetings but unstable on short clips and sensitive to its
pruning setting, so WhoSaid uses threshold clustering everywhere.

## 3. Name thresholds (ERes2NetV2)

| Auto-name at | Suggest "Name?" at | Registered person auto-named | Suggested | Wrong person auto-named* |
|---|---|---|---|---|
| **0.75** | **0.65** | **72%** | 14% | 4.3% |
| 0.80 | 0.65 | 54% | 32% | 2.9% |

\* per (speaker, registered person) pair, before WhoSaid's rule that one name is never given to two
speakers, so the real rate is lower. Enrolment in the app is 10 s of clean reading, which is easier than the
conversational snippets used here.

## 4. Full pipelines

| System | DER | Miss | Confusion |
|---|---|---|---|
| WhoSaid (ERes2NetV2, threshold 0.40) | 35.0% | 24.8% | 8.7% |
| sherpa-onnx pyannote-segmentation-3.0 + TitaNet-Small | 28.0% | 15.4% | 10.4% |
| Published, IndicDiarBench full set: pyannote community-1 / Anuvani | 21.7% / 17.1% | – | – |

WhoSaid's higher DER comes almost entirely from **overlapped speech**: it gives each moment to one person,
so the 20% of speech where two people talk at once counts as missed. Its confusion (wrong person) is lower
than the overlap-aware pipeline. Overlap detection is the next improvement.

**Caveat:** 20 recordings is a small sample; differences of 1-2 points are within noise.
